# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-route gate: does the copper of each current-carrying net hold its rail and stay cool at the net's i_max?

    width_check.py BOARD.kicad_pcb [NETLIST.json] [--verdict physics|ipc] [--basis branch|net] [--rise C] [--neck 1.0]
                   [--stub 0.1] [--injections FILE.json] [--intent FILE] [--heat-law ipc2221|ipc2152|hotter]
                   [--drop-split 0.5] [--j-max A_MM2] [--margin 0.9] [--copper-from HUMAN.kicad_pcb] [--no-estimate]
                   [--json OUT]

Two verdicts per net, both reported (JSON `ipc_verdict`, `physics_verdict`; `verdict` and `fail` follow `--verdict`):
- physics (the default): what the copper does. Fails on any of
  drop: DC drop at i_max from the highest source pad to the lowest load pad (same resistive solve; pads, vias and
    fill pieces ideal) over the allowance (`drop_allowance`: half of an intent drop.rail term on the rail, else half
    of drop_share x the rail voltage; drop_share the intent's requirements.drop_share, else 2 %, excite.dc's prior;
    voltage the intent's facts.nets.V_V, else the netlist's |v| range; a ground net the smallest rail; switch nodes
    are not judged on drop);
  heat: hottest point of the net's tracks over the rise limit (`--rise`, else the tighter of board.trace_rise_c and
    the intent's requirements.dT_max_K). Each track piece is a 1-D fin (`fin_network`): copper conduction k A along
    it, Joule heat I^2 rho / A, and a film G' to the board fitted so an infinitely long track at its IPC ampacity
    rises exactly the limit (`film_g`; IPC-2221 by default, `--heat-law`). Pieces join at their ends; pads are
    lumped sinks of their own copper's film, fill pieces sheet sinks (2 pi k t / ln(1.123 lambda / r0)), vias half
    barrels. A long narrow track therefore fails where IPC-2221 fails it; a short neck between wider copper rises
    little (decay length lambda = sqrt(kA / G'): 4 mm at 0.127 mm, 5.4 mm at 0.4 mm, 8.4 mm at 2 mm, 10 C).
    Length under a wider same-net track or inside a same-net pad is not a neck (its copper is the wider one's);
  current_density: a bare track piece (> 0.1 mm outside its pads and wider tracks) above `--j-max`, default 280
    A/mm^2: copper with no heat leaving melts in 1 s from 50 C at it (Onderdonk with copper's TCR, `j_fuse`), so
    conduction credit stops there (0.127 mm at 3 A is 675 A/mm^2; 0.4 mm at 3 A 214).
  Currents: the same flow shape as below, scaled so the sources inject i_max in total (not the largest track: a net
  whose pours carry the current then puts less on its tracks), with the `--stub` floor.
  Ground nets (netlist kind ground, or power_copper's grounds): `--injections` for the net if given; else the DC
  plan's if its sources cover i_max; else derived (`derive_ground`): every rail's loads return their current at
  their pins on that ground and the rail's source (traced upstream through parts with no ground pin, such as a
  fuse) takes it out, in amps, scaled up to i_max if the total is less; else the plan's partial flow; else i_max
  on every piece. JSON `ground_injections` says which (given / plan / derived / plan (partial) / fallback),
  `ground_rails` what each rail returned. The ipc verdict keeps the plan's ground flow.
  Each check fails at `--margin` (default 0.9) x its limit: i_max is often a class prior, so a net with no
  headroom is not a pass (corpus-combo: 11 nets the IPC rule flagged passed physics within 10 % of a limit).
- ipc (the gate until 2026-12, `--verdict ipc`): mm of track narrower than the IPC-2221 width for its current, as
  below; > 0.1 mm fails. Kept as information. It fails a 0.5 mm long, 0.4 mm entry to a 0.4 mm pin beside wide
  copper (a datasheet layout) and exempts any neck within `--neck` of a pad however thin; on long tracks the two
  verdicts agree by construction (the film fit).

Runs in the haslam venv (PYTHONPATH=<repo>/haslam/src, ~/.cache/haslambench/env.sh sourced: haslam reads the board
with its own parser and uses KiCad only to export the DSN). NETLIST.json is haslamsynth's `out/netlist.json`
(per-net `i_max`, `board.trace_rise_c`). A KiCad net-class track width is only the default for new tracks, not a
rule, so a router may neck a 3 A net to the board minimum while KiCad's DRC stays clean (obd-solar FRICTION.md #31);
this gate looks at the copper that was drawn.

Nets and i_max (W11.2): the netlist's power / high_current / ground / switching nets, each at its i_max. A net with no
i_max, or every power net of the board's brief when no netlist is given, gets one from net_current.py
(`netlist_with_estimates`; first tier that applies: declared > dc_plan > part_rating > rail_return > copper), with its
`tier`, `i_max_src` and `confidence` in the JSON and its flow `shape` used where the DC plan gives the net none (a
ground's after the plan's and the derived returns). A net judged at a low-confidence i_max (a part rating, 3 x a class
prior its own copper could not carry, the net's own copper) does not fail: its failing verdict reads `warn` (JSON
`warn`; exit status 0); so does a net that fails on drop alone at any estimated i_max (every tier but `declared`;
heat and current density still fail). `--copper-from` reads the designer's copper from the human layout when judging a router's
output; `--no-estimate` judges only the netlist's i_max nets (the gate before W11.2).

Current per segment (`--basis branch`, the default):
- The shape of the DC flow comes from a resistive solve of the net's routed copper
  (haslam.route.power_copper.branch_currents) under the evaluator's DC plan (haslam.excite.dc.planned_injections,
  driven by the board's intent file: rails, regulators, the loads its facts name), plus `--injections`
  ({net: {"REF.PAD": A, ...}}, positive into the copper) for nets the plan does not cover.
- The magnitude is the net's `i_max`: currents are scaled so the largest branch carries `i_max` (the plan is at
  the typical point; the gate is a worst-case check).
- Every segment carries at least `--stub` x i_max (default 0.1): a stub to a decoupling capacitor carries no DC but
  ripple and transients (judging it by the net total counted VBAT's zero-current stubs as failures: FRICTION.md #65).
- A net with no usable injections (no source and load on it) is judged by its `i_max` on every segment (`basis:
  net`, the conservative fallback); `--basis net` does that for every net.
IPC verdict's required width: IPC-2221, I = k dT^0.44 A^0.725 (A in mil^2, k 0.048 outer / 0.024 inner), 35 um
copper, rise `--rise` (default the netlist's board.trace_rise_c, else 10 C). The length of a segment within `--neck` mm
of a same-net pad is exempt (fine-pitch escapes; the rest of the segment is judged); the length under a same-net filled
zone is counted as poured (the pour carries the current; zones must be filled in the file).
Exit status 1 when any net fails the selected verdict. Validation and old-vs-new tables:
docs/research/routing/power-net-track-width.md#w11-physics-verdict-for-the-width-gate.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

MIL = 0.0254           # mm


def ipc2221_width_mm(amps, rise_c, copper_um, outer=True):
    if amps <= 0:
        return 0.0
    k = 0.048 if outer else 0.024
    area_mil2 = (amps / (k * rise_c ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (copper_um / 1000 / MIL) * MIL


def split_narrow(seg, pour, reach):
    """(under a pour, within neck reach of a pad, too narrow) lengths of one too-narrow segment, in that order of
    precedence; pour and reach are shapely geometries or None."""
    rest, under = seg, 0.0
    if pour is not None and not pour.is_empty:
        under = min(seg.intersection(pour).length, seg.length)
        rest = seg.difference(pour)
    near = min(rest.intersection(reach).length, rest.length) if (reach is not None and not rest.is_empty) else 0.0
    return under, near, max(0.0, rest.length - near)


def _key(a, b):
    return (round(a[0], 4), round(a[1], 4), round(b[0], 4), round(b[1], 4))


# ----------------------------------------------------------------------------- physics verdict
K_CU = 390.0           # W/(m K), haslam.materials.K_CU
RHO_CU = 1.72e-8       # ohm m at 20 C, haslam.materials.RHO_CU_OHM_MM
ALPHA_CU = 3.93e-3     # 1/K, haslam.materials.ALPHA_CU
CV_CU = 3.45e6         # J/(m^3 K): 8960 kg/m^3 x 385 J/(kg K), copper
T_PLATE = 0.020        # mm via plating, haslam.materials.VIA_PLATING_MM
T_AMB_C = 50.0         # warmest ambient, haslam.route.critical_physics.T_AMB_MAX_C
T_MELT_C = 1083.0      # copper's melting point
FUSE_S = 1.0           # J_MAX: the current density that melts copper in this time with no heat leaving it
DROP_SHARE = 0.02      # haslam.excite.dc.DROP_SHARE: rail + ground drop, share of the rail voltage
DROP_SPLIT = 0.5       # the rail's own copper's part of a rail + ground budget (its return takes the rest)
G_LINK = 1e2           # W/K: a track end in a pad or a fill piece sits at the pad's / fill's temperature
R0_FILL = 0.1          # mm: radius at which heat enters a pour from a track end (small: the cautious side)
W_SHEET = 5.0          # mm: the track width whose IPC film per area stands for a pour's


def j_fuse(t_s=FUSE_S, t0=T_AMB_C, t1=T_MELT_C):
    """A/mm^2 that heats copper with no heat loss from t0 to t1 C in t_s (Onderdonk's adiabatic fusing equation with
    copper's TCR: t = c_v / (rho alpha J^2) ln[(1 + alpha (t1 - 20)) / (1 + alpha (t0 - 20))]): 280 A/mm^2 at 1 s
    from 50 C (Onderdonk's chart: 289 from 40 C)."""
    lnr = math.log((1 + ALPHA_CU * (t1 - 20)) / (1 + ALPHA_CU * (t0 - 20)))
    return math.sqrt(CV_CU * lnr / (RHO_CU * ALPHA_CU * t_s)) / 1e6


MARGIN = 0.9          # physics verdict fails at 0.9 x each limit (corpus-combo REPLY.md: 11 nets passed within 10 %)
J_MAX = j_fuse()       # A/mm^2


def ampacity(w_mm, t_mm, rise, outer=True, law="ipc2221"):
    """Current (A) an infinitely long track carries at a temperature rise (C): IPC-2221 (I = k dT^0.44 A^0.725),
    IPC-2152 (the Brooks-Adam fit, dT = 215.3 I^2 W^-1.15 Th^-1, mils; outer only) or the smaller of the two
    ('hotter'); inner layers IPC-2221 internal under every law (haslam.route.critical_physics)."""
    a_mil2 = (w_mm / MIL) * (t_mm / MIL)
    i21 = (0.048 if outer else 0.024) * rise ** 0.44 * a_mil2 ** 0.725
    if not outer or law == "ipc2221":
        return i21
    i52 = math.sqrt(rise * (w_mm / MIL) ** 1.15 * (t_mm / MIL) / 215.3)
    return i52 if law == "ipc2152" else min(i21, i52)


def ipc_rise(i, w_mm, t_mm, rise, outer=True, law="ipc2221"):
    """Temperature rise (C) an infinitely long track reaches at current i under the law whose ampacity at `rise`
    is ampacity(): IPC-2221's I ~ dT^0.44 gives dT = rise (I / I_amp)^(1 / 0.44); IPC-2152's fit is dT ~ I^2
    ('hotter': whichever law set the ampacity)."""
    i21 = ampacity(w_mm, t_mm, rise, outer, "ipc2221")
    amp = ampacity(w_mm, t_mm, rise, outer, law)
    return rise * (i / amp) ** (1 / 0.44 if amp == i21 else 2.0)


def film_g(w_mm, t_mm, rise, outer=True, law="ipc2221"):
    """W/(m K): the heat a track loses to the board and the air per metre and kelvin, fitted so that an infinitely
    long track at its IPC ampacity for `rise` rises exactly `rise` (I^2 R' = G' rise). A long track then fails the
    physics verdict exactly where it fails IPC; a short one gets credit for what its ends conduct away."""
    i = ampacity(w_mm, t_mm, rise, outer, law)
    return i * i * RHO_CU / (w_mm * 1e-3 * t_mm * 1e-3) / rise


def _sinh_ratio(m, s):
    """(sinh(m - s) / sinh m, sinh s / sinh m), stable for any m > 0."""
    e2m = np.exp(-2 * m)
    return (np.exp(-s) * (1 - np.exp(-2 * (m - s))) / (1 - e2m), np.exp(s - m) * (1 - np.exp(-2 * s)) / (1 - e2m))


def fin_network(n, elems, sinks=(), links=(), samples=65):
    """Steady temperature rise of a network of 1-D fins (track pieces) over the board.

    n: number of nodes; elems: [(a, b, L m, kA W m/K, G' W/(m K), q' W/m)]: a piece from node a to node b with
    axial conductance k A, film G' and Joule heat q'; sinks: [(node, G W/K)] to ambient; links: [(a, b, G W/K)]
    lumped joints (via barrels, track ends in pads or fills). A uniform piece obeys kA T'' - G' T + q' = 0 exactly
    (T_inf = q'/G', lambda = sqrt(kA/G')): the heat it takes in at end a is
    sqrt(kA G') [(T_a - T_inf) coth m - (T_b - T_inf) csch m], m = L / lambda, so the node equations are exact.
    Returns (node rises, [(hottest rise, at fraction of L)] per piece)."""
    import scipy.sparse as SP
    import scipy.sparse.linalg as SPL
    rows, cols, vals = [], [], []
    rhs = np.zeros(n)

    def add(i, j, v):
        rows.append(i)
        cols.append(j)
        vals.append(v)
    par = []
    for a, b, L, kA, G, q in elems:
        m = min(max(L, 1e-7) / math.sqrt(kA / G), 300.0)
        c, ti = math.sqrt(kA * G), q / G
        par.append((m, ti))
        coth, csch = 1 / math.tanh(m), 1 / math.sinh(m)
        add(a, a, c * coth)
        add(b, b, c * coth)
        add(a, b, -c * csch)
        add(b, a, -c * csch)
        rhs[a] += c * ti * math.tanh(m / 2)
        rhs[b] += c * ti * math.tanh(m / 2)
    for k, g in sinks:
        add(k, k, g)
    for a, b, g in links:
        add(a, a, g)
        add(b, b, g)
        add(a, b, -g)
        add(b, a, -g)
    for k in range(n):
        add(k, k, 1e-12)                            # a floating piece (pads joined by a fill, no track) stays solvable
    T = np.atleast_1d(SPL.spsolve(SP.csc_matrix((vals, (rows, cols)), shape=(n, n)), rhs)) if n else np.zeros(0)
    hot = []
    for (a, b, *_), (m, ti) in zip(elems, par):
        s = np.linspace(0.0, m, samples)
        ra, rb = _sinh_ratio(m, s)
        th = ti + (T[a] - ti) * ra + (T[b] - ti) * rb
        k = int(np.argmax(th))
        hot.append((float(th[k]), k / (samples - 1)))
    return T, hot


def _volts(v):
    """A term's voltage ('150 mV', '0.15 V', 0.15) in volts, or None."""
    if isinstance(v, (int, float)):
        return float(v)
    m = re.match(r"\s*([-+0-9.eE]+)\s*(mV|uV|V)\s*$", str(v))
    return float(m.group(1)) * {"mV": 1e-3, "uV": 1e-6, "V": 1.0}[m.group(2)] if m else None


def _facts(intent):
    return ((intent or {}).get("facts") if (intent or {}).get("schema") == "haslam.intent/1" else intent) or {}


def drop_allowance(net, nl_nets, intent, split=DROP_SPLIT):
    """(volts the net's own copper may drop at i_max, where the number comes from), or (None, why not judged).

    1. An intent term on the rail (obs drop.rail, where.rail = net): its max;
    2. else the intent's requirements.drop_share (else haslam.excite.dc.DROP_SHARE, 2 %) of the rail voltage: the
       intent's facts.nets.<net>.V_V, else the largest |v| of the netlist's range; a ground net takes the smallest
       such voltage of the other judged nets (the tightest rail that returns through it).
    Both budgets are rail + ground copper together (the evaluator's drop.rail), so one net gets `split` of it."""
    for t in (intent or {}).get("terms") or []:
        if t.get("obs") == "drop.rail" and (t.get("where") or {}).get("rail") == net and _volts(t.get("max")):
            return split * _volts(t["max"]), f"{split:g} x intent term {t.get('id', '?')} ({t['max']}, rail + ground)"
    facts = _facts(intent)
    req = facts.get("requirements") or {}
    share, s_src = (float(req["drop_share"]), "intent drop_share") if req.get("drop_share") is not None else \
        (DROP_SHARE, "default drop_share")

    def volts(name):
        f = (facts.get("nets") or {}).get(name) or {}
        if f.get("V_V"):
            return abs(float(f["V_V"])), "intent V_V"
        v = [abs(float(x)) for x in ((nl_nets.get(name) or {}).get("v") or []) if x is not None]
        return (max(v), "netlist v range") if v and max(v) > 0 else (None, None)
    d = nl_nets.get(net) or {}
    if d.get("kind") == "switching":
        return None, "switch node: no rail voltage to hold (its loss shows as heat)"
    if d.get("kind") == "ground" or (d.get("v") and not any(float(x) for x in d["v"])):
        rails = [(volts(n)[0], n) for n, x in nl_nets.items()
                 if x.get("i_max") and n != net and x.get("kind") not in ("ground", "switching") and volts(n)[0]]
        if not rails:
            return None, "ground net, no rail voltage"
        v, r = min(rails)
        return split * share * v, f"{split:g} x {share:g} ({s_src}) x {v:g} V (smallest rail, {r})"
    v, v_src = volts(net)
    if not v:
        return None, "no rail voltage"
    return split * share * v, f"{split:g} x {share:g} ({s_src}) x {v:g} V ({v_src})"


def physics_net(net, tracks, vias, pads, fills, inj, i_net, rise, *, outer=None, t_of=None, stub=0.1, law="ipc2221",
                v_allow=None, board_h=1.6, j_max=J_MAX, sliver=0.1, absolute=False, margin=MARGIN):
    """Physics verdict of one net's routed copper at i_max (module docstring). absolute: take inj as amps (derived
    ground returns, ground_injections) instead of scaling the sources to i_net. pads: [(token, geometry, layers)];
    fills: {layer: [polygons]}; inj: {"REF.PAD": A} (with both signs, currents follow the resistive solve scaled so
    the largest piece carries i_net, and the drop is judged; else every piece carries i_net); outer: the outer
    copper layers (None: all); t_of: {layer: copper mm}. Returns drop, hottest rise and current density results."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.route import power_copper as P
    t_of = t_of or {}
    st = {"want_graph": True}
    flow = any(v > 0 for v in inj.values()) and any(v < 0 for v in inj.values())
    P.branch_currents(net, tracks, vias, pads, fills, inj if flow else {}, stats=st)
    g = st.get("graph")
    r = {"basis": "net", "physics_fail": []}
    if not g:
        return r
    V, keys, pieces = g["V"], g["keys"], g["tracks"]
    cur = [abs(t.width / max(x1 - x0, 1e-3) * (V[a] - V[b])) for a, b, t, x0, x1 in pieces]
    # the net delivers i_max: its sources together inject i_max (the IPC verdict scales the largest track instead,
    # which overstates the tracks of a net whose pours carry most of the current; for one path they agree)
    total = sum(v for v in inj.values() if v > 0)
    # (a flow the pours carry whole leaves the tracks at the stub floor, not at i_net)
    scale = (1.0 if absolute else i_net / total) if (flow and total > 0) else 0.0
    if scale:
        r["basis"] = "branch"
    amps = [max(c * scale, stub * i_net) for c in cur] if scale else [i_net] * len(cur)
    t_min = min(t_of.values(), default=0.035)
    # drop at i_max, from the highest source pad to the lowest load pad, in the net's own copper (pads, vias and
    # fill pieces ideal, as power_copper joins them)
    if scale:
        pv = {k[1]: V[i] for k, i in keys.items() if k[0] == "p"}
        srcs = [pv[k] for k, v in inj.items() if v > 0 and k in pv]
        loads = {k: pv[k] for k, v in inj.items() if v < 0 and k in pv}
        if srcs and loads:
            worst = min(loads, key=loads.get)
            r["drop_mv"] = round((max(srcs) - loads[worst]) * RHO_CU / (t_min * 1e-3) * scale * 1e3, 2)
            r["drop_load"] = worst
    if v_allow is not None:
        r["drop_allow_mv"] = round(v_allow * 1e3, 2)
    # what of each piece is bare: not inside a same-net pad, nor under a wider same-net track (its end cap or its run:
    # a 0.4 mm entry from a 2 mm track is 0.4 mm wide only beyond the 2 mm track's round end)
    padu = defaultdict(list)
    for _tok, gm, lys in pads:
        for lay in (lys or []):
            padu[lay].append(gm)
    padu = {lay: unary_union(v) for lay, v in padu.items()}
    wider = {}

    def cover(lay, w):
        k = (lay, round(w, 4))
        if k not in wider:
            wider[k] = unary_union([LineString([u.start, u.end]).buffer(u.width / 2) for u in tracks
                                    if u.net == net and u.layer == lay and u.width > 1.05 * w
                                    and math.dist(u.start, u.end) > 0])
        return wider[k]

    def bare(t, x0, x1):
        if x1 <= x0:
            return None
        seg = LineString([t.start, t.end])
        out = LineString([seg.interpolate(x0), seg.interpolate(x1)])
        for c in (padu.get(t.layer), padu.get("*.Cu"), cover(t.layer, t.width)):
            if c is not None and not c.is_empty and not out.is_empty:
                out = out.difference(c)
        return out
    # heat: every track piece a fin over its bare length (the covered rest is the wider copper's); pads, fill pieces
    # and vias at its ends
    ext = (lambda lay: True) if outer is None else (lambda lay: lay in outer)
    elems, info = [], []
    for (a, b, t, x0, x1), i in zip(pieces, amps):
        tm, w = t_of.get(t.layer, 0.035), max(t.width, 1e-3)
        A = w * 1e-3 * tm * 1e-3
        out = bare(t, x0, x1)
        lb = out.length if out is not None else 0.0
        elems.append((a, b, lb * 1e-3, K_CU * A, film_g(w, tm, rise, ext(t.layer), law), i * i * RHO_CU / A))
        info.append((t, x0, x1, i, w, tm, out))
    inv = {i: k for k, i in keys.items()}
    via_of = {(v.uuid or (v.x, v.y)): v for v in vias if v.net == net}
    links = []
    for a, b, _tag in g["links"]:
        vk = next((k for k in (inv[a], inv[b]) if k[0] == "v"), None)
        if vk is not None:                          # half a barrel between the via and each layer it joins
            d = getattr(via_of.get(vk[1]), "drill", 0.3) or 0.3
            links.append((a, b, K_CU * math.pi * (d + T_PLATE) * T_PLATE * 1e-3 / (board_h / 2)))
        else:
            links.append((a, b, G_LINK))
    pad_geo = {tok: (gm, lys) for tok, gm, lys in pads}
    sinks = []
    for k, i in keys.items():
        if k[0] == "p" and k[1] in pad_geo:
            gm, lys = pad_geo[k[1]]
            xs, ys = gm.minimum_rotated_rectangle.exterior.coords.xy
            e = sorted(math.dist((xs[j], ys[j]), (xs[j + 1], ys[j + 1])) for j in range(2))
            wp, lp = max(e[0], 0.05), max(e[1], 0.05)
            n_l = max(1, sum(1 for lay in (lys or []) if lay.endswith(".Cu")))
            # the pad's own copper as a lumped film; no credit for the part's leads (the cautious side)
            sinks.append((i, n_l * film_g(wp, t_min, rise, True, law) * lp * 1e-3))
        elif k[0] == "f":
            polys = fills.get(k[1]) or []
            fg = polys[k[2]] if k[2] < len(polys) else None
            tm = t_of.get(k[1], 0.035)
            kt = K_CU * tm * 1e-3
            lam = math.sqrt(kt / (film_g(W_SHEET, tm, rise, True, law) / (W_SHEET * 1e-3))) * 1e3     # mm
            rad = math.sqrt(fg.area / math.pi) if fg is not None else lam
            # a sheet fed at radius R0_FILL, losing heat within min(its film length, its own radius)
            sinks.append((i, 2 * math.pi * kt / math.log(max(1.123 * min(lam, rad) / R0_FILL, 1.5))))
    _T, hot = fin_network(len(keys), elems, sinks, links)
    r["rise_limit_c"] = rise
    if hot:
        j = max(range(len(hot)), key=lambda e: hot[e][0])
        t, x0, x1, i, w, tm, out = info[j]
        if out is not None and not out.is_empty:
            pt = out.interpolate(hot[j][1] * out.length)
            pt = (pt.x, pt.y)
        else:
            L = math.dist(t.start, t.end)
            f = (x0 + hot[j][1] * (x1 - x0)) / L if L > 0 else 0.0
            pt = (t.start[0] + f * (t.end[0] - t.start[0]), t.start[1] + f * (t.end[1] - t.start[1]))
        # the stretch: the pieces joined end to end (not through pads, vias or fills) to the hottest one at no more
        # than 1.05 x its width
        adj = defaultdict(list)
        for e, (a, b, *_rest) in enumerate(elems):
            if info[e][4] <= 1.05 * w:
                adj[a].append(e)
                adj[b].append(e)
        seen, todo = {j}, [j]
        while todo:
            e = todo.pop()
            for nd in elems[e][:2]:
                for e2 in adj[nd]:
                    if e2 not in seen:
                        seen.add(e2)
                        todo.append(e2)
        r["hot_rise_c"] = round(hot[j][0], 2)
        r["hot_at"] = dict(x=round(pt[0], 3), y=round(pt[1], 3), layer=t.layer, width_mm=round(w, 3),
                           stretch_mm=round(sum(elems[e][2] for e in seen) * 1e3, 2), amps=round(i, 3),
                           ipc_rise_c=round(ipc_rise(i, w, tm, rise, ext(t.layer), law), 1))
    # current density: a track piece outside its pads above j_max (A/mm^2) would melt within FUSE_S if its conduction
    # failed, so no conduction credit lets it pass (pieces with less than `sliver` mm bare are ignored)
    jw, jat = 0.0, None
    for t, x0, x1, i, w, tm, out in sorted(info, key=lambda e: -e[3] / (e[4] * e[5])):
        if out is not None and out.length > sliver:
            c = out.interpolate(out.length / 2)
            jw, jat = i / (w * tm), dict(x=round(c.x, 3), y=round(c.y, 3), layer=t.layer, width_mm=round(w, 3),
                                         amps=round(i, 3), bare_mm=round(out.length, 3))
            break                                   # sorted by J: the first bare piece is the densest
    r["j_a_mm2"] = round(jw, 1)
    r["j_limit_a_mm2"] = round(j_max, 1)
    if jat:
        r["j_at"] = jat
    # each check fails at `margin` x its limit (a net judged at a guessed i_max with no headroom is not a pass)
    r["margin"] = margin
    if "drop_mv" in r and v_allow is not None and r["drop_mv"] > margin * v_allow * 1e3:
        r["physics_fail"].append("drop")
    if r.get("hot_rise_c", 0.0) > margin * rise + 1e-6:
        r["physics_fail"].append("heat")
    if jw > margin * j_max:
        r["physics_fail"].append("current_density")
    return r


def _flows(d):
    return any(v > 0 for v in d.values()) and any(v < 0 for v in d.values())


def rail_flows(inj_by_net, imax, grounds, shape_nets=()):
    """{rail: {token: A}}: each non-ground net's injections in amps at its worst case. A rail with an i_max is
    scaled so its sources inject i_max; one without keeps the plan's amps, unless its injections are a shape only
    (`shape_nets`: from --injections), which then has no magnitude and is left out."""
    out = {}
    for net, inj in inj_by_net.items():
        if net in grounds:
            continue
        tot = sum(v for v in inj.values() if v > 0)
        if tot <= 0 or not any(v < 0 for v in inj.values()):
            continue
        if net in imax:
            k = imax[net] / tot
        elif net in shape_nets:
            continue
        else:
            k = 1.0
        out[net] = {t: v * k for t, v in inj.items()}
    return out


def derive_ground(gnd, rails, part_pins, depth=4):
    """({token: A} on ground net `gnd`, notes): the return currents of `rails` ({rail: {token: A}}, rail_flows).
    Each load (negative token) injects its current at its part's pins on `gnd` (split evenly); the rail's source
    parts take the rail's returned total out at their pins on `gnd`, in proportion to what they source. A source
    with no pin on `gnd` (a fuse, a diode, a series FET) passes the question upstream: the sources of the rails
    it loads, up to `depth` steps. A regulator is a load on its input rail and a source of its output rail, so its
    ground pins carry input minus output current. A rail whose loads have no pin on `gnd`, or whose source ground
    is not found, adds nothing (noted). part_pins: {ref: {net: [tokens]}}."""
    loads_of, sources_of = defaultdict(set), defaultdict(dict)
    for rail, inj in rails.items():
        for tok, v in inj.items():
            ref = tok.rsplit(".", 1)[0]
            if v < 0:
                loads_of[ref].add(rail)
            elif v > 0:
                sources_of[rail][ref] = sources_of[rail].get(ref, 0.0) + v

    def ground_of(ref, seen):
        pins = (part_pins.get(ref) or {}).get(gnd)
        if pins:
            return {ref: 1.0}
        if len(seen) >= depth:
            return {}
        out = {}
        for r2 in loads_of.get(ref, ()):
            if r2 in seen:
                continue
            tot = sum(sources_of[r2].values())
            for s2, v in sources_of[r2].items():
                for g, w in ground_of(s2, seen | {r2}).items():
                    out[g] = out.get(g, 0.0) + w * v / tot
        return out
    inj, notes = defaultdict(float), []
    for rail, flow in sorted(rails.items()):
        back = 0.0
        add = defaultdict(float)
        for tok, v in flow.items():
            pins = (part_pins.get(tok.rsplit(".", 1)[0]) or {}).get(gnd)
            if v < 0 and pins:
                for p in pins:
                    add[p] += -v / len(pins)
                back += -v
        if back <= 0:
            continue
        tot = sum(sources_of[rail].values())
        sinks = defaultdict(float)
        for s, v in sources_of[rail].items():
            for g, w in ground_of(s, {rail}).items():
                sinks[g] += w * v / tot
        if not sinks:
            notes.append(f"{rail}: no ground pin of its source on {gnd}")
            continue
        norm = sum(sinks.values())
        for g, w in sinks.items():
            pins = part_pins[g][gnd]
            for p in pins:
                add[p] -= back * w / norm / len(pins)
        for p, v in add.items():
            inj[p] += v
        notes.append(f"{rail}: {back:.3g} A")
    return {p: v for p, v in inj.items() if abs(v) > 1e-12}, notes


def ground_injections(gnd, i_net, given, plan, rails, part_pins, shape=None):
    """(injections, source, absolute, notes) of ground net `gnd` for the physics verdict: `given` (--injections) as they
    are; else the DC plan's when its sources cover i_net; else the rails' returns (derive_ground), in amps, scaled up
    to i_net when they total less (a derived total above i_net stands: the loads draw it); else the plan's flow
    scaled to i_net ('plan', partial); else the netlist's part-role shape (net_current.infer_shape: connector ground
    pads in, IC ground pads out; 'part roles'); else none ('fallback': every piece carries i_net)."""
    def flows(d):
        return any(v > 0 for v in d.values()) and any(v < 0 for v in d.values())
    if given and flows(given):
        return given, "given", False, []
    if plan and flows(plan) and sum(v for v in plan.values() if v > 0) >= i_net:
        return plan, "plan", False, []
    der, notes = derive_ground(gnd, rails, part_pins)
    if flows(der):
        tot = sum(v for v in der.values() if v > 0)
        k = i_net / tot if tot < i_net else 1.0
        return {p: v * k for p, v in der.items()}, "derived", True, notes
    if plan and flows(plan):
        return plan, "plan (partial)", False, notes
    if shape and flows(shape):
        return shape, "part roles", False, notes
    return {}, "fallback", False, notes


def low_confidence_warns(r):
    """A net judged at a low-confidence i_max (a part rating, the net's own copper: net_current.py) warns instead of
    failing: the estimate is a bound, not what the board draws."""
    if r.get("confidence") == "low":
        for k in ("ipc_verdict", "physics_verdict"):
            if r.get(k) == "fail":
                r[k] = "warn"
    # drop alone on an estimated i_max (any tier but `declared`) warns too: on 170 human corpus layouts 33 of 40
    # medium-confidence fails were drop only, on 3 x a class-prior current over copper that runs cool (W11.2,
    # placement-approach REPLY.md). Heat and current density fail on any tier: they are what a router's neck breaks.
    elif (r.get("tier", "declared") != "declared" and r.get("physics_verdict") == "fail"
          and set(r.get("physics_fail") or ()) == {"drop"}):
        r["physics_verdict"] = "warn"
    return r


def netlist_with_estimates(board_path, nl, intent_path=None, rise=10.0, margin=MARGIN, copper_from=None):
    """`nl` (a haslamsynth netlist dict, or None: the board alone) with i_max filled in by net_current.estimate for
    every current-carrying net that has none: a netlist's power / high_current / ground / switching nets without
    i_max, or, with no netlist, every power net of the board's brief. Each filled net carries `tier`, `i_max_src`,
    `confidence` and its flow `shape`; a net the design states keeps its i_max (confidence high)."""
    sys.path.insert(0, str(Path(__file__).parent))
    import net_current as NC
    nl = json.loads(json.dumps(nl)) if nl else {"board": {"trace_rise_c": rise}, "nets": []}
    have = {n["name"]: n for n in nl["nets"]}
    want = None if not nl["nets"] else {n for n, d in have.items()
                                        if d.get("kind") in ("power", "high_current", "ground", "switching")}
    ip = Path(intent_path) if intent_path else Path(board_path).with_suffix(".haslam_intent.json")
    op = json.loads(ip.read_text()) if ip.exists() else None
    declared = {n: float(d["i_max"]) for n, d in have.items() if d.get("i_max")}
    if want is not None and want <= set(declared):
        return nl                                   # every current-carrying net states its i_max
    est, _meta = NC.estimate(board_path, declared=declared, operating=op, nets=want, rise=rise, gate_margin=margin,
                             copper_from=copper_from)
    for n, e in est.items():
        d = have.get(n)
        if d is None:
            d = have[n] = {"name": n, "kind": e["kind"], **({"v": e["v"]} if e.get("v") else {})}
            nl["nets"].append(d)
        if d.get("i_max"):
            d.setdefault("confidence", "high")
            d.setdefault("tier", "declared")
            if e.get("shape"):
                d.setdefault("shape", e["shape"])
            continue
        for k in ("i_max", "tier", "i_max_src", "confidence", "shape", "shape_src"):
            if k in e:
                d[k] = e[k]
    return nl


def check(board_path, netlist_path, rise=None, neck=1.0, stub=0.1, basis="branch", injections=None, verdict="physics",
          law=None, drop_split=DROP_SPLIT, j_max=J_MAX, intent=None, margin=None, estimate=True, copper_from=None):
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.route import power_copper as P

    nl = json.loads(Path(netlist_path).read_text()) if netlist_path else None
    rise_given = rise is not None
    rise = rise if rise_given else float(((nl or {}).get("board") or {}).get("trace_rise_c") or 10.0)
    if estimate or nl is None:
        nl = netlist_with_estimates(board_path, nl, intent, rise, MARGIN if margin is None else margin, copper_from)
    imax = {n["name"]: float(n["i_max"]) for n in nl["nets"] if n.get("i_max")}
    nl_nets = {n["name"]: n for n in nl["nets"]}
    pc = P.PowerCopper(board_path, {}, log=lambda *a, **k: None)
    if law is None:
        from haslam.route.critical_physics import heat_law
        law = heat_law()
    # the intent (limits only: the DC plan keeps pc.op, so both verdicts see the same injections): --intent, else
    # <board>.haslam_intent.json beside the board (as layout.sh's physics stage), else the board's HASLAM_OPERATING
    ip = Path(intent) if intent else Path(board_path).with_suffix(".haslam_intent.json")
    intent = json.loads(ip.read_text()) if ip.exists() else pc.op
    # the physics verdict's rise limit: --rise, else the tighter of the board's trace_rise_c and the intent's
    # requirements.dT_max_K
    dt_req = (_facts(intent).get("requirements") or {}).get("dT_max_K")
    rise_phys = rise if (rise_given or dt_req is None) else min(rise, float(dt_req))
    pads = defaultdict(list)
    for fps in pc.sp.pads_by_fp.values():
        for p in fps:
            if p.kind == "pad" and isinstance(p.owner, tuple):
                pads[p.net].append((f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers))
    inj_all = {}
    if basis == "branch":
        try:
            from haslam.excite import dc as DC
            inj_all = DC.planned_injections(load(Path(board_path)), pc.op) or {}
        except Exception as e:                      # no intent file, or a plan the evaluator cannot build
            print(f"width_check: no DC plan ({type(e).__name__}: {e}); nets without --injections use i_max")
    extra = injections or {}
    shapes = {n["name"]: n["shape"] for n in nl["nets"] if n.get("shape")}
    outer = {pc.sp.cu[0], pc.sp.cu[-1]} if pc.sp.cu else set()
    cu_um = 35.0
    # ground returns for the physics verdict: every net's flow, each part's pins per net
    grounds = {n for n, d in nl_nets.items() if d.get("kind") == "ground"} | set(getattr(pc, "ground", ()) or ())
    part_pins = defaultdict(lambda: defaultdict(list))
    inj_by_net, used_shape = {}, set()
    for n, lst in pads.items():
        for tk, _g, _l in lst:
            part_pins[tk.rsplit(".", 1)[0]][n].append(tk)
        toks = {tk for tk, _g, _l in lst}
        d = {k: v for k, v in inj_all.items() if k in toks}
        d.update({k: float(v) for k, v in (extra.get(n) or {}).items()})
        if not _flows(d) and n in shapes and n not in grounds:
            d = {k: float(v) for k, v in shapes[n].items()}     # the netlist's shape: its estimate's flow
            used_shape.add(n)
        if d:
            inj_by_net[n] = d
    rails = rail_flows(inj_by_net, imax, grounds, shape_nets=set(extra) | used_shape)
    out = {}
    for net, i_net in imax.items():
        mine = [t for t in pc.board.tracks if t.net == net]
        if not mine:
            continue
        tokens = {tk for tk, _g, _l in pads[net]}
        inj = {k: v for k, v in inj_all.items() if k in tokens}
        inj.update({k: float(v) for k, v in (extra.get(net) or {}).items()})
        if net in used_shape:
            inj = dict(inj_by_net[net])
        cur, used = {}, "net"
        if basis == "branch" and any(v > 0 for v in inj.values()) and any(v < 0 for v in inj.values()):
            st = {}
            P.branch_currents(net, pc.board.tracks, pc.board.vias, pads[net], pc.fills.get(net) or {}, inj, stats=st)
            ti = st.get("track_i", [])
            if ti:
                peak = max(i for _ln, i in ti)
                scale = i_net / peak if peak > 0 else 0.0
                for ln, i in ti:
                    c = list(ln.coords)
                    cur[_key(c[0], c[-1])] = i * scale
                used = "branch"
        geoms = [g for _tk, g, _l in pads[net]]
        reach = unary_union([g.buffer(neck) for g in geoms]) if geoms else None
        fills = pc.fills.get(net) or {}               # {layer: [polygons]} of this net's filled zones
        pour = {lay: unary_union(polys) for lay, polys in fills.items() if polys}
        r = {"i_max": i_net, "basis": used, "zone": bool(fills), "min_mm": math.inf, "short_mm": 0.0,
             "exempt_mm": 0.0, "poured_mm": 0.0, "total_mm": 0.0, "need_max_mm": 0.0}
        for t in mine:
            L = math.dist(t.start, t.end)
            i = max(cur.get(_key(t.start, t.end), cur.get(_key(t.end, t.start), 0.0)), stub * i_net) \
                if used == "branch" else i_net
            need = ipc2221_width_mm(i, rise, cu_um, t.layer in outer)
            r["total_mm"] += L
            r["min_mm"] = min(r["min_mm"], t.width)
            r["need_max_mm"] = max(r["need_max_mm"], need)
            if t.width + 1e-6 < need and L > 0:
                # judge the too-narrow length piece by piece: the part under a same-net filled pour is carried by
                # the pour (power_copper's zones into pads, FRICTION.md #68), the part within `neck` of a same-net
                # pad is a fine-pitch escape, the rest is too narrow. (Judging whole segments by their end points
                # exempted a straight pad-to-pad run of any length; an all-or-nothing 90 % pour rule gave no credit
                # to a track half under a pour.)
                under, near, short = split_narrow(LineString([t.start, t.end]), pour.get(t.layer), reach)
                r["poured_mm"] += under
                r["exempt_mm"] += near
                r["short_mm"] += short
        for k in ("min_mm", "short_mm", "exempt_mm", "poured_mm", "total_mm", "need_max_mm"):
            r[k] = round(r[k], 3)
        # a net with pours is judged too: only its tracks outside the pours can fail (a whole-board GND pour covers
        # all of them); "zone" now just marks that pours carry part of it
        # ignore slivers between pour edges and pad reach
        r["ipc_verdict"] = "fail" if r["short_mm"] > 0.1 else "pass"
        allow, allow_src = drop_allowance(net, nl_nets, intent, drop_split)
        p_inj, p_abs, g_src = (inj if basis == "branch" else {}), False, None
        if basis == "branch" and net in grounds:
            plan_g = {k: v for k, v in inj_all.items() if k in tokens}
            given_g = {k: float(v) for k, v in (extra.get(net) or {}).items()}
            p_inj, g_src, p_abs, g_notes = ground_injections(net, i_net, given_g, plan_g, rails, part_pins,
                                                             shapes.get(net))
        ph = physics_net(net, pc.board.tracks, pc.board.vias, pads[net], fills, p_inj, i_net,
                         rise_phys, outer=outer or None, t_of=dict(pc.sp.tcu), stub=stub, law=law, v_allow=allow,
                         board_h=pc.sp.thickness, j_max=j_max, absolute=p_abs,
                         margin=MARGIN if margin is None else margin)
        if g_src:
            ph["ground_injections"] = g_src
            ph["ground_rails"] = g_notes
            if g_src == "derived":
                ph["ground_return_a"] = round(sum(v for v in p_inj.values() if v > 0), 3)
        ph["drop_allow_src"] = allow_src
        ph["physics_basis"] = ph.pop("basis")
        r.update(ph)
        r["physics_verdict"] = "fail" if r["physics_fail"] else "pass"
        # where i_max came from: a low-confidence estimate (a part rating, the net's own copper) only warns
        d = nl_nets.get(net) or {}
        r.update(tier=d.get("tier", "declared"), confidence=d.get("confidence", "high"))
        for k in ("i_max_src", "shape_src"):
            if d.get(k):
                r[k] = d[k]
        low_confidence_warns(r)
        r["verdict"] = r["physics_verdict"] if verdict == "physics" else r["ipc_verdict"]
        out[net] = r
    fails = sorted(n for n, r in out.items() if r["verdict"] == "fail")
    return {"rise_c": rise, "neck_mm": neck, "stub": stub, "basis": basis, "verdict": verdict, "heat_law": law,
            "rise_limit_c": rise_phys, "j_limit_a_mm2": round(j_max, 1), "drop_split": drop_split, "nets": out,
            "fail": fails, "warn": sorted(n for n, r in out.items() if r["verdict"] == "warn"), "fail_ipc": sorted(n for n, r in out.items() if r["ipc_verdict"] == "fail"),
            "fail_physics": sorted(n for n, r in out.items() if r["physics_verdict"] == "fail")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("netlist", nargs="?", help="haslamsynth netlist.json (omit: estimate every power net)")
    ap.add_argument("--basis", choices=("branch", "net"), default="branch")
    ap.add_argument("--rise", type=float, default=None,
                    help="allowed temperature rise, C (default: the netlist's board.trace_rise_c, else 10)")
    ap.add_argument("--neck", type=float, default=1.0, help="mm from a same-net pad within which narrow is allowed")
    ap.add_argument("--stub", type=float, default=0.1, help="minimum share of i_max any segment carries (branch)")
    ap.add_argument("--injections", help="JSON {net: {\"REF.PAD\": A}} for nets the DC plan does not cover")
    ap.add_argument("--verdict", choices=("physics", "ipc"), default="physics",
                    help="what fails a net: its drop, hottest rise and current density (physics, the default) or its "
                         "too-narrow length against IPC-2221 (ipc, the gate before 2026-12); both are reported")
    ap.add_argument("--heat-law", choices=("ipc2221", "ipc2152", "hotter"), default=None,
                    help="long-track limit the film is fitted to (default HASLAM_TRACK_HEAT, else ipc2221)")
    ap.add_argument("--drop-split", type=float, default=DROP_SPLIT,
                    help="share of a rail + ground drop budget the net's own copper may use (default 0.5)")
    ap.add_argument("--j-max", type=float, default=J_MAX,
                    help=f"A/mm^2 no track piece outside its pads may exceed (default {J_MAX:.0f}: copper melts in "
                         f"{FUSE_S:g} s at it with no heat leaving)")
    ap.add_argument("--margin", type=float, default=MARGIN,
                    help="physics verdict fails at this fraction of each limit (drop, rise, current density); "
                         "default %(default)s: i_max is often a prior, so a net at its limit is not a pass")
    ap.add_argument("--intent", help="haslam intent file for the limits (default: <board>.haslam_intent.json)")
    ap.add_argument("--copper-from", help="estimates read the designer's copper from this file of the same board "
                                          "(the human layout of a router's output); default the board itself")
    ap.add_argument("--no-estimate", action="store_true",
                    help="judge only the netlist's nets with an i_max (no net_current estimates for the rest)")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    inj = json.loads(Path(a.injections).read_text()) if a.injections else None
    res = check(a.board, a.netlist, a.rise, a.neck, a.stub, a.basis, inj, a.verdict, a.heat_law, a.drop_split,
                a.j_max, a.intent, a.margin, not a.no_estimate, a.copper_from)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    for net, r in sorted(res["nets"].items(), key=lambda kv: (kv[1]["verdict"] != "fail", kv[0])):
        print(f"{r['verdict']:4} {net}: {r['i_max']:g} A ({r['basis']}; {r['tier']}, {r['confidence']} confidence"
              + (f": {r['i_max_src']}" if r.get("i_max_src") else "") + ")")
        if "drop_mv" in r and "drop_allow_mv" in r:
            drop = f"drop {r['drop_mv']:.0f} of {r['drop_allow_mv']:.0f} mV (to {r['drop_load']})"
        elif "drop_mv" in r:
            drop = f"drop {r['drop_mv']:.0f} mV, not judged ({r['drop_allow_src']})"
        else:
            drop = "drop not judged (no source and load)"
        h = r.get("hot_at") or {}
        heat = (f"hottest {r['hot_rise_c']:.1f} of {r['rise_limit_c']:g} C at ({h['x']:.2f}, {h['y']:.2f}) "
                f"{h['layer']}, {h['width_mm']:.3f} mm wide stretch of {h['stretch_mm']:.1f} mm, {h['amps']:.2f} A "
                f"(IPC long-track {h['ipc_rise_c']:.0f} C)") if h else "no tracks"
        jd = f"J {r['j_a_mm2']:.0f} of {r['j_limit_a_mm2']:.0f} A/mm^2"
        if r.get("j_at"):
            jd += f" at ({r['j_at']['x']:.2f}, {r['j_at']['y']:.2f})"
        why = f" ({', '.join(r['physics_fail'])})" if r["physics_fail"] else ""
        print(f"     physics {r['physics_verdict']}{why}: {drop}; {heat}; {jd}")
        print(f"     ipc {r['ipc_verdict']}: widest need {r['need_max_mm']:.2f} mm; narrowest {r['min_mm']:.3f} mm; "
              f"{r['short_mm']:.1f} of {r['total_mm']:.1f} mm too narrow ({r['exempt_mm']:.1f} mm exempt at pads, "
              f"{r['poured_mm']:.1f} mm under pours)")
    print(f"width_check: {len(res['fail'])} net(s) fail, {len(res['warn'])} warn ({res['verdict']} verdict). "
          f"physics {len(res['fail_physics'])}: "
          f"drop, rise {res['rise_limit_c']:g} C (fins fitted to {res['heat_law']}), "
          f"J {res['j_limit_a_mm2']:g} A/mm^2; "
          f"ipc {len(res['fail_ipc'])}: IPC-2221 width at {res['rise_c']:g} C; basis {res['basis']}")
    return 1 if res["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
