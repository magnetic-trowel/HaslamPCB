# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional EM evaluation of a laid-out board: every aggressor's pad currents injected into a
field solve of the board's copper (haslam.em), every observer read through its adjoint pattern.

    python -m haslam.excite.evaluate BOARD.kicad_pcb [--pitch 0.25] [--window x0 y0 x1 y1]
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from haslam.intent.facts import part_name, part_text
from haslam.physics import criteria as CR

from . import dc as DC
from . import harm as HA
from . import models as M
from . import observe as O
from . import params as PA
from . import quantity as QT
from . import sources as S


NO_COPPER = 1e-4         # A per unit source: a pattern below this everywhere is the circuit's leak, not current


def _vin_net(bd, brief, st):
    """A cell's input rail: the inductor's terminal that is not the switch node."""
    uuid = {u: p["ref"] for u, p in brief["parts"].items()}
    ref = uuid.get(st.get("inductor"))
    nets = {bd.net_of.get(t) for t in bd.net_of if ref and t.startswith(ref + ".")}
    nets.discard(st.get("sw"))
    nets.discard(None)
    return min(nets, default=None)          # a set: the first by name, not by hash (a coupled inductor has more)


RULE_EXTS = (".kicad_pro", ".kicad_dru")       # the project files that carry a board's design rules


def _rule_files(stem):
    """The project files of board path stem `stem` (a Path without suffix) that exist."""
    return [stem.with_suffix(e) for e in RULE_EXTS if stem.with_suffix(e).exists()]


def project_rules(path, project=None):
    """Where a board's design rules come from: dict(source, files, note). files: project files to put beside a copy
    of the board (empty: use the board as it is). In order:
    - `project` given: a .kicad_pro / .kicad_dru (its stem's pair), or a folder holding board.kicad_pro (else the one
      .kicad_pro in it);
    - the board's own (<stem>.kicad_pro / .kicad_dru beside it): nothing to do;
    - the harness's task folder: one in/board.kicad_pro beside the board or one folder below it (a method's output
      next to its task, as haslambench and restart.py lay them out; the harness scores the output with it);
    - none: KiCad's default rules, said in a note. Zone fills (clearance, minimum width, thermal relief) and so DC
      continuity follow these rules: on its defaults a pour the project connects can refill as islands (pst-m3's canhat
      r0 output: +3V3 in three pieces on the defaults, one under the project's 0.15 mm clearance)."""
    p = Path(path)
    if project:
        q = Path(project)
        if q.is_dir():
            pros = [q / "board.kicad_pro"] if (q / "board.kicad_pro").exists() else sorted(q.glob("*.kicad_pro"))
            if len(pros) != 1:
                raise ValueError(f"project {project}: {len(pros)} .kicad_pro files; name one")
            q = pros[0]
        files = _rule_files(q.with_suffix(""))
        if not files:
            raise ValueError(f"project {project}: no {' or '.join(RULE_EXTS)}")
        return dict(source="given", files=files, note=f"rules: the project {q.with_suffix('')} (given)")
    if _rule_files(p.with_suffix("")):
        return dict(source="board", files=[], note=None)
    cands = [c for c in [p.parent / "in" / "board.kicad_pro"] + sorted(p.parent.glob("*/in/board.kicad_pro")) if c.exists()]
    if len(cands) == 1:
        return dict(source="task", files=_rule_files(cands[0].with_suffix("")),
                    note=f"rules: the task folder's project {cands[0]} (as the harness scores this output)")
    return dict(source="defaults", files=[],
                note="rules: KiCad's defaults: no .kicad_pro/.kicad_dru beside the board"
                     + (f" ({len(cands)} task folders beside it: ambiguous)" if cands else "")
                     + " and none given (evaluate(project=...), --project); zone fills and DC continuity may differ from "
                       "the board's own rules")


def with_rules(path, files, folder):
    """A copy of board `path` in `folder` as board.kicad_pcb with the project files `files` beside it (board.<ext>):
    every reader (KiCad's refill, haslam's rule reader) then sees the board's own rules. Returns the copy's path."""
    dst = Path(folder) / "board.kicad_pcb"
    shutil.copy2(path, dst)
    for f in files:
        shutil.copy2(f, dst.with_suffix(Path(f).suffix))
    return str(dst)


def _amps_text(text, value, ref):
    from haslam.intent.facts import interval
    from .generics import amps
    return "" if amps(text) else f"{interval(value, f'facts.parts.{ref}.rated_A')[0]:g} A"


def part_texts(brief, intent=None):
    """{ref: the words a part is looked up by}: the brief's, and what the facts say the part is (haslam.intent.facts.name_parts)."""
    text = {p["ref"]: part_text(p, intent) for p in brief["parts"].values()}
    for ref, d in ((intent or {}).get("parts") or {}).items():
        if ref in text and isinstance(d, dict):
            text[ref] += "".join(f" {w}" for w in (d.get("technology"), d.get("rated_A") is not None and _amps_text(text[ref], d["rated_A"], ref)) if w)
    return text


def part_values(brief, intent=None):
    """{ref: the text that decides which part it is (haslam.excite.beliefs.part_words)}: the part number the facts give, else the board's value."""
    return {p["ref"]: part_name(p, intent) for p in brief["parts"].values()}


def ledger_for(bd, brief, srcs, intent=None):
    """The assumption ledger of the board's aggressors: {source name: {param: Param}}, Ledger."""
    from haslam.circuit.netlist import Netlist  # noqa: F401  (part text comes from the brief's parts)
    from .beliefs import Ledger
    from .heat import generic_drop
    L, text, value = Ledger(), part_texts(brief, intent), part_values(brief, intent)
    uuid = {u: p["ref"] for u, p in brief["parts"].items()}
    P = {}
    for s in srcs:
        if s.kind == "cell":
            st = next((x for x in brief.get("structures") or [] if x.get("id") == s.meta["cell"]), {})
            ctrl = uuid.get(st.get("controller"))
            rect = next((uuid.get(u) for u, _ in st.get("loop") or []
                         if bd.part_kind.get(uuid.get(u), ("",))[0] == "diode"), None)
            P[s.name] = PA.cell(L, s, brief, bd, intent, text.get(ctrl, ""), text.get(rect, ""),
                                vin_net=_vin_net(bd, brief, st), rect_value=value.get(rect), value=value.get(ctrl),
                                fets=PA.external_fets(st, brief, bd))
            if rect and (drop := generic_drop(rect, text.get(rect, ""))):       # of the same diode as its capacitance; the heat band lists it
                P[s.name]["V_f"] = drop
        else:
            P[s.name] = PA.generic(L, s, s.kind, intent)
    return P, L


def _turnoff_currents(bd, brief, srcs, P, cps, bands):
    """Each cell's turn-off current at each corner, (subject, "I_pk_A"): the inductor's peak I + dI/2
    (haslam.physics.converter.turnoff_current, dI from haslam.excite.ripple at the corner's V, D, f_sw and the inductor's
    circuit value at the fundamental). Cells without an inductor in their circuit keep I (no key)."""
    from haslam.physics.converter import turnoff_current
    from . import ripple as RP
    for s in srcs:
        if s.kind != "cell" or "I" not in (P.get(s.name) or {}):
            continue
        e, _ = RP.inductor_elem(bd, brief, s)
        f0 = (bands.get(s.name) or {}).get("fund")
        if e is None or not f0:
            continue
        L = (e.z(2 * math.pi * f0)).imag / (2 * math.pi * f0)
        if not L > 0:
            continue
        sub = P[s.name]["I"].subject
        for cp in cps[s.name]:
            val = {k[1]: v for k, v in cp.items()}
            cp[(sub, "I_pk_A")] = turnoff_current(val.get("I_A", 0.0), RP.ripple_amplitude(val, L))


def assume_stackup(b):
    """(the stackup the field solve uses, hazards, assumption text) for a board. A file's stackup stands. Without one
    the board reader has already put in the fab's standard build (haslam.board.stackup), the same for every layout of
    a board since it depends only on the layer count and thickness; it is reported here."""
    from haslam.board.stackup import fab_default
    su = b.stackup
    if su.source == "file":
        return su, [], None
    new = su if su.source == "assumed" else fab_default(su.copper, su.thickness)
    n, gaps = len(new.copper), new.gaps
    um = "/".join(f"{t * 1e3:.3g}" for t in new.cu_thickness)
    text = (f"stackup: the board states {'none' if new.cu_source == 'assumed' else 'its copper thicknesses but no dielectrics'}; "
            f"{n} copper layers, assumed {', '.join(f'{g:.3g}' for g in gaps)} mm dielectrics (JLCPCB's build for an order "
            f"without a stackup requirement), {'assumed' if new.cu_source == 'assumed' else 'stated'} {um} um copper")
    hz = dict(code="stackup_assumed", severity="warn" if n > 2 else "info", category="data",
              message=f"{text}. Loop inductance scales with the dielectric height, so absolute inductive harms rest on this.",
              objects=[], evidence=dict(copper_layers=n, gaps_mm=[round(g, 4) for g in gaps], gaps_source="assumed",
                                        cu_mm=[round(t, 4) for t in new.cu_thickness], cu_source=new.cu_source,
                                        source="haslam.board.stackup (jlcpcb.com/impedance, read 2026-12-24)"),
              fix="State the board's stackup in the KiCad board setup.")
    return new, [hz], text


def board_window(b, margin=3.0):
    """The field solve's window: the pads' extent plus `margin` mm, grown to hold the board outline and every piece of
    copper (tracks, arcs, vias, zones) with 0.5 mm to spare. The pads alone cut off copper routed beyond the
    outermost pad (a backplane's 5 V feed looping around its last connector), and the evaluator then found the
    rail open where KiCad finds it connected. With an outline, a layout's copper lies inside it, so every layout of
    one placement gets the same window (and raster)."""
    from haslam.board import geom, transform

    boxes = [o.bounds for o in (getattr(b, "outline", None) or []) if not o.is_empty]
    for fp in b.footprints:
        for p in fp.pads:
            x, y = transform.pad_xy(fp, p)
            boxes.append((x - margin, y - margin, x + margin, y + margin))
    for t in getattr(b, "tracks", None) or []:
        w = t.width / 2 + 0.5
        mid = getattr(t, "mid", None)
        pts = [t.start, t.end] if mid is None else geom.arc_points(t.start, mid, t.end)
        if mid is not None:
            w += geom.ARC_TOL  # cover the exact sweep beyond the tessellated chords
        boxes.append((min(p[0] for p in pts) - w, min(p[1] for p in pts) - w, max(p[0] for p in pts) + w,
                      max(p[1] for p in pts) + w))
    for v in getattr(b, "vias", None) or []:
        r = v.size / 2 + 0.5
        boxes.append((v.x - r, v.y - r, v.x + r, v.y + r))
    for z in getattr(b, "zones", None) or []:
        if getattr(z, "net", None) and getattr(z, "outline", None) is not None and not z.outline.is_empty:
            bx = z.outline.bounds
            boxes.append((bx[0] - 0.5, bx[1] - 0.5, bx[2] + 0.5, bx[3] + 0.5))
    if not boxes:
        raise ValueError("cannot size a field window without board geometry")
    x0, y0, x1, y1 = zip(*boxes)
    return min(x0), min(y0), max(x1), max(y1)


def coarsen_pitch(window, pitch, n_layers, max_cells):
    """(pitch, note): the raster pitch doubled until the window's cells (nx ny layers) fit max_cells, and why. The
    window is the board's pad extent, the same for every layout of one placement, so two layouts of a board always
    share their pitch."""
    if not max_cells:
        return pitch, None
    p0 = pitch
    cells = lambda p: math.ceil((window[2] - window[0]) / p) * math.ceil((window[3] - window[1]) / p) * n_layers
    n0 = cells(pitch)
    while cells(pitch) > max_cells:
        pitch *= 2
    if pitch == p0:
        return pitch, None
    return pitch, (f"mesh: pitch {pitch:g} mm, not {p0:g}: the window at {p0:g} mm holds {n0 / 1e6:.2f}M cells, over the "
                   f"budget of {max_cells / 1e6:.2f}M (memory and time grow faster than the cells); inductance bias "
                   f"scales with the pitch, the same for every layout of this board")


def passive_evidence(bd):
    """Nominal host circuit before any what-if or corner substitution."""
    rows = {ref: dict(kind="L", L_H=d["L"], DCR_ohm=d["DCR"], DCR_source=d["source"],
                      nominal_source=d.get("nominal_source"), basis=d["basis"])
            for ref, d in bd.inductors.items()}
    for e in bd.circuit.elems:
        if e.kind == "C" and "C_nominal" in e.par:
            rows[e.name] = dict(kind="C", nominal_F=e.par["C_nominal"], effective_F=e.par["C"],
                                ESR_ohm=e.par["ESR"], ESL_H=e.par["ESL"],
                                nominal_source=e.par.get("nominal_source"), bias_curve=e.par.get("bias_curve"))
    return rows


def evaluate(path, pitch=0.25, window=None, nsub=2, b=None, brief=None, fills=None, log=print, lumped=True,
             intent=None, n_corners=16, seed=0, dc=True, max_cells=None, cells=True, cell_pitch=None, cell_skin=True,
             drc=None, scope=None, add_parts=(), remove_parts=(), edits=(), sources=None, project=None, controller_evidence=None,
             signed=False, transfer_probe=None, stitch_sites=()):
    """Every harm of a laid-out board, across the parameters' intervals.

    Each aggressor's pattern is solved in two bands: its switching fundamental (current split by the
    parts' C and ESR) and the edge band (split by ESL). Per (observer, aggressor) pair the copper's
    layout share is |Z| at the fundamental and L at the edge (the solve minus the same parts with
    ideal copper). Harm sizes (haslam.excite.harm) are evaluated at the typical point and at seeded
    corners of the intervals (haslam.excite.beliefs). lumped: two-pad parts are branches of the copper
    model and only the other parts' pads are injected. cells: each switching cell's hot loop solved again in a
    window at cell_pitch (default haslam.excite.hotloop.CELL_PITCH), its primaries in the result's `cells`. drc: a
    KiCad DRC report of this board (path or dict; None: drc.json or score/drc.json beside the board if present;
    False: none): a cell whose loop member it lists as unconnected is an open cell. scope "losses": only what the
    loss terms need (the cells' own bands, their overshoot observers, the switch-node capacitance, the DC and heat
    bands, the windows); every other source and observer is set up as in the full evaluation (the same mesh and network,
    so the values computed are the full evaluation's) but not solved, and only the SCOPE_KINDS observations are
    reported (ev["scope"]; haslam.intent marks terms on other kinds incomplete). add_parts: hypothetical parts (add_part
    specs, "C:PAD_A:PAD_B:VALUE") placed between two existing pads with no copper of their own: the exact check of a
    haslam.intent.advise what-if. remove_parts: refs taken out of the circuit (their pads and copper stay).
    edits: any circuit edit spec of apply_edit (add, remove, series, value, move). sources: solve only these
    aggressors (a targeted re-solve: no DC, heat or switch-node capacitance; the result is `partial` and
    haslam.intent.advise splices it into the full evaluation it came from)."""
    if scope not in (None, "losses"):
        raise ValueError(f"scope {scope!r}: None or 'losses'")
    loops = scope == "losses"
    from .beliefs import board_facts
    intent = board_facts(intent, path)
    # the board's own design rules (zone clearances and minimum widths decide whether a fill connects): its project
    # files, wherever they are (with_project); without them KiCad refills on its defaults
    rules = project_rules(path, project)
    src_path, workdir = path, None
    if rules["files"]:
        workdir = tempfile.TemporaryDirectory(prefix="haslam-eval-")        # removed when evaluate returns
        path = with_rules(path, rules["files"], workdir.name)
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.em import solve as ES
    from haslam.em.kicad import BoardMesh, canonical_order
    from .beliefs import corners, n_points
    from .heat import part_draws
    from haslam.board import pinfacts as PF
    from haslam.intent.facts import name_parts
    t0 = time.time()
    b = b or load(path)
    canonical_order(b)                       # the file's item order must not change any result
    # the schematic's pin facts the intent was compiled with (operating facts `pins`): the same circuit
    n_pins = PF.apply(b, (intent or {}).get("pins"))
    named = name_parts(b, intent or {})      # a part number or a winding resistance the facts give
    b.stackup, stack_hz, stack_text = assume_stackup(b)
    # inverting buck-boost cells: recognised for the evaluator unless HASLAM_CELLS_INVERTING=0 (haslam.circuit.roles)
    from haslam.circuit.roles import cells_inverting
    brief = brief or B.build(b, facts=intent or None, inverting=cells_inverting(True))   # the same facts as the physics
    brief, intent = S.resolved_legs(brief, intent)
    bd = M.build(b, brief, intent)
    passives = passive_evidence(bd)
    bd.radios = dict((intent or {}).get("radios") or {})        # the operating facts' radios
    added = [apply_edit(bd, b, e) for e in [f"add:{a}" for a in add_parts] + [f"remove:{r}" for r in remove_parts]
             + list(edits)]
    srcs = S.add_all(bd, brief, intent=intent)
    obs = O.observers(bd, brief, srcs)
    bd.controller_evidence = controller_evidence or {}
    P, ledger = ledger_for(bd, brief, srcs, intent)
    O.rate_overshoot(obs, P, records=True)
    obs = O.rate_victims(obs, P, ledger, bd, brief, srcs, intent)
    if stitch_sites and transfer_probe is None:
        raise ValueError("stitch gradients require a transfer probe")
    if transfer_probe is not None:
        if not sources or scope or not lumped or signed:
            raise ValueError("transfer probe requires targeted lumped sources without other scope or signed mode")
        if sum(o.kind == "victim" and o.name == transfer_probe for o in obs) != 1:
            raise ValueError("unknown or ambiguous victim " + transfer_probe)
        cells = False
    if sources is not None:
        unknown = set(sources) - {s.name for s in srcs}
        if unknown:
            raise ValueError(f"sources {sorted(unknown)} unknown; sources: {[s.name for s in srcs]}")
        srcs = [s for s in srcs if s.name in set(sources)]
        obs = [o for o in obs if o.kind != "overshoot" or o.meta.get("source") in set(sources)]
        dc = False
    dcp = DC.plan(b, brief, bd, P, srcs, intent) if dc else None
    from haslam.physics.coverage import host_plan, finish
    plan = host_plan(b, brief, intent or {}, srcs, obs, dcp, n_points(n_corners),
                     diagnostic=bool(scope or sources is not None or not dc or not cells or not cell_skin))
    for p in (dcp.params + dcp.volt_params if dcp else []):
        ledger.add(p)
    key = "Ja" if lumped else "J"
    # the two bands of each aggressor
    bands = {}
    for s in srcs:
        f_fund = P[s.name]["f_sw"].typ
        f_edge = O.gentle_f(s)
        bands[s.name] = {"fund": f_fund, "edge": max(f_edge, 2 * f_fund) if f_fund >= f_edge else f_edge}
    pats, vid, pads = {}, {}, set()
    for s in srcs:
        for band, f in bands[s.name].items():
            sol = bd.circuit.solve(f, [s])[s.name]
            pats[(s.name, band)] = (f, sol[key])
            vid[(s.name, band)] = O.ideal(bd, sol)
            pads |= {p for p, j in sol[key].items() if abs(j) > 1e-9}
    freqs = sorted({f for (_, _), (f, _) in pats.items()})
    opats, jfull = {}, {}
    for o in obs:
        for f in freqs:
            opats[(o.name, f)] = O.pattern(bd, o, f, active=lumped)
            pads |= {p for p, j in opats[(o.name, f)].items() if abs(j) > 1e-9}
            if o.kind in WHATIF_KINDS and not loops:
                # the full ideal-copper pattern (every pad): with the layout's share of each pad's potential it
                # gives the pickup by pads (haslam.intent.advise re-weights it for a changed circuit at the node)
                jfull[(o.name, f)] = O.pattern(bd, o, f, active=False)
    if lumped or dcp:
        pads |= {p for e in bd.circuit.elems if e.pa and e.pb for p in (e.pa, e.pb)}
    if dcp:
        pads |= dcp.dc_pads
    if window is None:
        window = board_window(b)
    n_cu = len(b.stackup.gaps) + 1 if getattr(b, "stackup", None) is not None else 2
    pitch, pitch_note = coarsen_pitch(window, pitch, n_cu, max_cells)
    if pitch_note:
        log(pitch_note)
    bm = BoardMesh(path, window, pitch, nsub=nsub, b=b, fills=fills)
    priced = {bd.net_of.get(p) for J in [v for _, v in pats.values()] + list(opats.values())
              for p, j in J.items() if abs(j) > 1e-9} - {None}
    mesh_rep, mesh_notes = mesh_report(bm.m, priced, nsub)
    if bm.topology is not None:
        # the raster against the board's connectivity (haslam.em.topology): what it bridged, what it could not
        from haslam.em import topology as T
        mesh_rep["topology"] = {k: (v[:50] if isinstance(v, list) else v) for k, v in bm.topology.items()}
        mesh_notes = T.notes(bm.topology) + mesh_notes
    missing = []
    for p in sorted(pads):
        try:
            bm.pad(p)
        except (KeyError, ValueError):
            missing.append(p)
    n_lumped = 0
    from .circuit import lump_into

    def tpad(t):
        if t not in bm.m.terminals:
            raise KeyError(t)
        return t
    base = list(bm.m.lumped)
    if lumped:
        n_lumped = len(lump_into(bd.circuit, tpad, lambda a, c, zf, nm: bm.m.part(a, c, name=nm, zf=zf)))
    net = ES.Network(bm.m)
    op = ES.Operator(net)
    if dcp:
        # the DC copper: only the parts that conduct at DC (a capacitor is open; a closed path through one
        # would hide an open in the copper)
        ac = bm.m.lumped
        bm.m.lumped = list(base)
        lump_into(SimpleNamespace(elems=[e for e in bd.circuit.elems if e.kind in DC.DC_KINDS]), tpad,
                  lambda a, c, zf, nm: bm.m.part(a, c, name=nm, zf=zf))
        net_dc = ES.Network(bm.m)
        bm.m.lumped = ac
        op_dc = ES.Operator(net_dc)
    log(f"{n_lumped} parts lumped into the copper; mesh {bm.m.nx}x{bm.m.ny}x{len(bm.m.layers)} at {pitch} mm, "
        f"{len(srcs)} sources, {len(obs)} observers, {len(pads)} pads ({len(missing)} outside or unresolved), "
        f"bands {[round(f / 1e6, 3) for f in freqs]} MHz, setup {time.time() - t0:.1f}s")
    solved, solver_stats = {}, []
    cell_names = {s.name for s in srcs if s.kind == "cell"}
    rcu = {}             # cell -> its copper resistance at f_sw (ohm): the copper's own dissipation
    lcu = {}             # cell -> its copper inductance at the edge band (H): the copper's own stored energy
    last = {}            # source -> (f, injections, solution): the start of its next band's solve
    for f in freqs:
        keys = [k for k, (ff, _) in pats.items() if ff == f and (not loops or k[0] in cell_names)]
        injs = [{p: j for p, j in pats[k][1].items() if p in bm.m.terminals} for k in keys]
        # a pattern whose every injection is the circuit's leak (G_LEAK): the source's current closes inside
        # its part (a core current from a rail no other part is on): none of it reaches the copper
        none_ = [all(abs(j) < NO_COPPER for j in pats[k][1].values()) for k in keys]
        for k in (k for k, z in zip(keys, none_) if z):
            solved[k] = (None, dict(unbalanced=0, no_copper=True))
        keys = [k for k, z in zip(keys, none_) if not z]
        injs = [i for i, z in zip(injs, none_) if not z]
        t_band = time.time()
        # a switching cell's loop is open only when more than CELL_LEAK of its current has no way out: a driver's or
        # sensor's unrouted island taking a few per mille (kestrel's half bridges: 0.1-0.4 % into the gate driver's
        # supply island at 20 kHz) changes its loop values by under 2 % and is no open hot loop
        probe_system = ES.System(op, f) if transfer_probe is not None and keys else None
        band_res = ES.potentials_many(bm.m, injs, f, net=net, op=op, light=True, system=probe_system,
                                      x0=[_band_start(last.get(k[0]), inj, f, net.n_br) for k, inj in zip(keys, injs)],
                                      leak=[CELL_LEAK if k[0] in cell_names else 1e-3 for k in keys]) \
            if keys else []
        if (signed or transfer_probe is not None) and band_res:
            from .decompose import work
            probes = obs if signed else [o for o in obs if o.name == transfer_probe]
            work(bm.m,net,op,f,band_res,probes,opats,detail=transfer_probe is not None,
                 system=probe_system,sites=stitch_sites)
        del probe_system
        for k, inj, res in zip(keys, injs, band_res):
            v, info = res
            if not info.get("converged", True):
                v = None
            solved[k] = (v, info)
            if v is None or info.get("x") is None:
                continue
            last[k[0]] = (f, inj, info["x"])
            if k[0] in cell_names and k[1] == "fund" and info.get("I") is not None:
                # The cell's own copper dissipation per A^2, excluding redistribution of parts' ESR losses.
                nb_cu = net.off["l"]
                rcu[k[0]] = float(np.sum(net.R[:nb_cu] * np.abs(info["I"][:nb_cu]) ** 2))
        if band_res:
            solver_stats.append(_solver_row(f, band_res, time.time() - t_band))
            log("solver: " + _solver_line(solver_stats[-1]))
        # the harms read only each pattern's pad potentials: its full solution (every branch current and node
        # potential: hundreds of MB on a large board) is kept only as the warm start of the source's next band
        for _, info in band_res:
            info.pop("x", None), info.pop("I", None), info.pop("net", None), info.pop("op", None)
        for sn in [sn for sn in last if max(bands[sn].values()) <= f]:
            del last[sn]
    if lumped:
        lcu = _edge_loops(bd, bm, base, tpad, srcs, bands, solved, cell_names, log)
    notes = ([pitch_note] if pitch_note else []) + list(mesh_notes) + ([rules["note"]] if rules.get("note") else [])
    # a fact on the id a controller's channels share (haslam.circuit.cellid) speaks for each of them: said, never taken for one channel
    notes += [f"facts.{x['what']}: read for every channel of that controller ({', '.join(x['cells'])}); state a channel's own on its id"
              for x in (brief.get("facts") or {}).get("shared") or []]
    if stack_text:
        notes.append(stack_text)
        bd.assumptions.append(stack_text)
    if n_pins:
        notes.append(f"pins: {n_pins} pads took their pin type and name from the operating facts (the schematic's)")
    uncomputed = []
    open_cells = {}          # a cell whose hot loop is open: {source: where}, priced at its caps below
    # an aggressor whose pattern drives current into a pad outside the copper model loses that current
    # from its solve: its harms are not computed (a dropped contribution is not a zero one)
    miss = set(missing)
    for s in srcs:
        if loops and s.kind != "cell":
            continue
        out_ = sorted({p for band in bands[s.name] for p, j in pats[(s.name, band)][1].items() if p in miss and abs(j) > 1e-9})
        if out_:
            notes.append(f"{s.name}: pads outside the copper model ({', '.join(out_[:6])}): its harms are not computed")
            uncomputed.append(s.name)
    # a cell whose loop member KiCad's DRC lists as unconnected: open, whatever loop the remaining copper closes
    drc_rep, drc_src = load_drc(src_path, drc)
    for name, where in drc_open_cells(drc_rep, brief, srcs).items():
        if name in uncomputed:
            continue
        notes.append(f"{name}: loop member unconnected in KiCad's DRC ({drc_src}): {where}: its harms are not computed; "
                     f"its hot loop is priced open, at its caps")
        uncomputed.append(name)
        open_cells[name] = f"DRC unconnected: {where}"
    pairs = []
    open_obs = {}            # an observer -> why its pattern does not close in the copper, or None
    closes = _circuit_closes(bd, lumped)
    ref_of_ = {u: p.get("ref") for u, p in (brief.get("parts") or {}).items()}
    cell_parts = {}
    for st_ in brief.get("structures") or []:
        if st_.get("kind") == "commutation_cell":
            us = [st_.get("controller")] + list((st_.get("switches") or {}).values())
            cell_parts[st_["id"]] = {ref_of_.get(u) for u in us if u} - {None}
    for s in srcs:
        if s.name in uncomputed or (loops and s.kind != "cell"):
            continue
        res = {}
        for band, f in bands[s.name].items():
            v, info = solved[(s.name, band)]
            if info["unbalanced"]:
                where = open_note(info, bd.net_of)
                notes.append(f"{s.name}: copper open: {where} (unrouted or outside the window): "
                             f"its harms are not computed" + ("; its hot loop is priced open, at its caps"
                                                               if s.kind == "cell" else ""))
                uncomputed.append(s.name)
                if s.kind == "cell":
                    open_cells[s.name] = where
                res = None
                break
            if not info.get("converged", True):
                notes.append(f"{s.name}: copper solve did not converge at {f:g} Hz; its harms are not computed")
                uncomputed.append(s.name)
                res = None
                break
            res[band] = (f, v)
        if res is None:
            continue
        if any(v is None for _, v in res.values()):
            notes.append(f"{s.name}: none of its current reaches the copper (it closes inside its part): its layout "
                         f"harms are zero")
        for o in obs:
            if o.kind == "overshoot" and o.meta.get("source") != s.name:
                continue
            if loops and o.kind != "overshoot":
                continue
            if own_input_pin(o, s, cell_parts):
                continue
            if o.kind != "overshoot" and any(v is not None for _, v in res.values()):
                # an observer whose own pattern does not close in the copper (its net is unrouted): the pickup would
                # be read across two pieces whose potentials share no reference, a number the open sets, not the
                # layout. (A cell's own loop is the aggressor's pattern, checked above.)
                if o.name not in open_obs:
                    Js = [opats[(o.name, f)] for f, _ in res.values()]
                    open_obs[o.name] = _open_observer(net, Js, miss, bd.net_of) if all(closes(J) for J in Js) else None
                    if open_obs[o.name]:
                        notes.append(f"{o.name}: its copper is open: {open_obs[o.name]}: its harms are not computed")
                        uncomputed.append(f"observer:{o.name}")
                if open_obs[o.name]:
                    continue
            z, tr = {}, {}
            for band, (f, v) in res.items():
                if v is None:
                    z[band] = 0j
                    continue
                Jk = opats[(o.name, f)]
                # the layout's share: the copper solve minus the same parts with ideal copper
                z[band] = O.bilinear(Jk, v) - (O.bilinear(Jk, vid[(s.name, band)]) if lumped else 0.0)
                tr[band] = transfer(jfull.get((o.name, f)), v, vid[(s.name, band)], f, z[band])
                if (signed or o.name == transfer_probe) and o.kind=="victim":
                    from .decompose import report
                    ideal=O.bilinear(Jk,vid[s.name,band]) if lumped else 0j
                    tr[band]["work_ohm"]=report(solved[s.name,band][1]["signed"][o.name],ideal,z[band])
                    if transfer_probe is not None:
                        tr[band]["net_work_ohm"] = solved[s.name,band][1]["net_work"][o.name]
                        if stitch_sites:
                            tr[band]["stitch_gradients"] = solved[s.name,band][1]["stitches"][o.name]
            w_e = 2 * math.pi * res["edge"][0]
            # Lz: the layout's share at the edge band (the open check below); Le: a cell's own loop at its copper's
            # stored energy with the capacitors at their edge model (lcu, _edge_loops); other pairs (a mutual) at the
            # share
            Lz = z["edge"].imag / w_e
            own = o.kind == "overshoot" and s.name in lcu
            pairs.append(dict(o=o, s=s, Zf=z["fund"], Le=lcu[s.name] if own else Lz, Lz=Lz, Rcu=rcu.get(s.name),
                              transfer=tr))
    # a cell whose loop closes only through impedance a working loop never has (its copper share's resistance at f_sw
    # above LOOP_LOSS_FRAC V / I, or its reactance at the edge band above V / I) carries no commutated current: its copper is effectively open (it
    # closes through a resistor, a small capacitor, a part's leak). Its values would be no layout's (gecko5 U14 under a
    # keep-out read L -19388 nH, R 99 kOhm): it is an open cell, priced at its caps, never reported as a value
    for pr in [pr for pr in pairs if pr["o"].kind == "overshoot" and pr["s"].kind == "cell"]:
        s, Pc = pr["s"], P[pr["s"].name]
        # the load V / I is a magnitude: a -12 V cell is checked as a +12 V one (signed, it was never judged open)
        V, I = (abs(Pc["V"].typ) if "V" in Pc else 0.0), (Pc["I"].typ if "I" in Pc else 0.0)
        if not (V > 0 and I > 0):
            continue
        z_load = V / I
        w_e = 2 * math.pi * bands[s.name]["edge"]
        # resistance at f_sw above OPEN_R_FRAC V / I, or reactance at the edge band above V / I: no working loop
        R_cu, X_cu = max(pr["Zf"].real, 0.0), abs(pr["Lz"]) * w_e
        if R_cu > OPEN_R_FRAC * z_load or X_cu > z_load:
            where = (f"the loop closes only through R {R_cu:.3g} ohm at f_sw, L {pr['Lz'] * 1e9:.4g} nH at "
                     f"{bands[s.name]['edge'] / 1e6:.3g} MHz: beyond a working loop for the cell's load V / I = "
                     f"{z_load:.3g} ohm (R above {OPEN_R_FRAC:g} V / I, or |X| above V / I)")
            notes.append(f"{s.name}: copper effectively open: {where}: its harms are not computed; its hot loop is "
                         f"priced open, at its caps")
            uncomputed.append(s.name)
            open_cells[s.name] = where
    pairs = [pr for pr in pairs if pr["s"].name not in open_cells]
    # harms at the typical point and at the corners of each aggressor's intervals
    # each aggressor's adverse vertex in the direction its own pairs' harm measures (corners' score)
    by_src = {}
    loop_L = {pr["s"].name: pr["Le"] for pr in pairs if pr["o"].kind == "overshoot"}
    for pr in pairs:
        by_src.setdefault(pr["s"].name, []).append(pr)

    def src_score(name):
        """corners' score and limit: the price of the source's pairs at a point, and the share of its switch's rating."""
        prs = by_src.get(name) or []
        if not prs:
            return {}
        own, rest = ([pr for pr in prs if (pr["o"].kind == "overshoot") == x] for x in (True, False))

        def share(pt):                      # ring_volts takes the turn-off's edge
            val = {k[1]: v for k, v in pt.items()}
            return max(HA.rating_u(val, HA.ring_volts(pr["s"].meta.get("ring"), pr["Zf"], pr["Le"], val)[0]) for pr in own)

        def score(pt):
            val = {k[1]: v for k, v in pt.items()}
            if name in loop_L:
                val["t_i_s"] = HA.ring_edge(val, loop_L[name])
            return (HA.price("overshoot", share(pt)) if own else 0.0) + sum(
                HA.price(pr["o"].kind, HA.pair_u(pr["o"].kind, pr["o"].bound, pr["Zf"], pr["Le"], val, O.rx_at(pr["o"], name, pt))[0]) for pr in rest)
        return dict(score=score, limit=share if own else None)
    parts = part_draws(P, n_corners, seed)
    cps = {s.name: corners(P[s.name].values(), n=n_corners, seed=seed, parts=parts, **src_score(s.name)) for s in srcs}
    _turnoff_currents(bd, brief, srcs, P, cps, bands)
    bus_limits = []
    for pr in pairs:
        if pr["o"].kind == "overshoot":         # what bus this layout allows, at the typical point and at the worst of the others
            at = [HA.bus_limit(pr["Zf"], pr["Le"], {k[1]: v for k, v in pt.items()}, pr["s"].meta.get("ring")) for pt in cps[pr["s"].name]]
            if at[0] is not None:
                bus_limits.append(dict(source=pr["s"].name, V_typ=round(at[0], 3), V_worst=round(min(at), 3), V_abs=P[pr["s"].name]["V_max"].typ))
    for name, Lp in loop_L.items():
        for pt in cps[name]:
            val = {k[1]: v for k, v in pt.items()}
            if "t_on_s" in val:             # from here on t_i_s is the faster edge at this layout's loop, t_off_s the turn-off's
                key_i = next(k for k in pt if k[1] == "t_i_s")
                pt[(key_i[0], "t_off_s")] = val["t_i_s"]
                pt[key_i] = HA.ring_edge(val, Lp)
    ncp = n_points(n_corners)
    harms = []
    observations = []
    hazards = []
    tot = [0.0] * ncp
    for pr in pairs:
        o, s = pr["o"], pr["s"]
        us, parts_, vals, fs, simple = [], None, [], [], []
        for c in range(ncp):
            val = {k[1]: v for k, v in cps[s.name][c].items()}
            u, d = HA.pair_u(o.kind, o.bound, pr["Zf"], pr["Le"], val, O.rx_at(o, s.name, cps[s.name][c]))
            if o.kind == "overshoot":       # the switch's rating against the ring estimate; d keeps the simple one (docs: hot-loops.md)
                est_V = HA.ring_volts(s.meta.get("ring"), pr["Zf"], pr["Le"], val)[0]
                u, d = HA.rating_u(val, est_V), dict(d, bound=max(HA.v_abs_at(val) - QT.Magnitude.bound(val.get("V_V", 0.0)), 1e-3))
            if c == 0:
                parts_ = (dict(f_worst_MHz=round(d["f_worst"] / 1e6, 1) if d["f_worst"] else None) if o.kind == "cm" else
                          dict(volts=d["volts"], bound=d["bound"] if math.isfinite(d["bound"]) else None,
                               edge_share=round(d["ve"] / d["volts"], 3) if d["volts"] else None))
                if "effect" in d:
                    # the receiver's view (haslam.excite.receivers) and the old DC-budget ratio beside it
                    bl = o.meta.get("bound_legacy")
                    parts_.update(effect=d["effect"], budget=d["budget"], receiver=o.meta["rx"].kind,
                                  u_legacy=(d["volts"] / bl) if bl else None)
            if o.kind == "cm":
                fs.append(d["f_worst"])
                vals.append(u * O.cm_v_lim(d["f_worst"]) if d["f_worst"] else 0.0)
            elif o.kind == "overshoot":
                simple.append(d["volts"])
                vals.append(est_V)
            else:
                vals.append(d["volts"])
            us.append(u)
            tot[c] += HA.price(o.kind, u)
        observations.append(O.observation(bd, o, s, vals, us, fs,
                                          ref_value=(parts_ or {}).get("bound") if o.meta.get("rx") else None))
        if pr.get("transfer"):
            observations[-1]["transfer"] = pr["transfer"]
        if o.kind == "overshoot":
            observations[-1]["u_scale"] = "rating"      # haslam.excite.harm.on_rating
            rep, hz, note = _ring_report(pr, [{k[1]: v for k, v in pt.items()} for pt in cps[s.name]], vals, simple, P[s.name],
                                         next((x["V_typ"] for x in bus_limits if x["source"] == s.name), None))
            observations[-1]["ring"] = rep
            parts_.update(estimate_V=vals[0], share_typ=rep["share_typ"], share_top=rep["share_top"])
            hazards += hz
            notes += note
        harms.append(dict(observer=o.name, source=s.name, kind=o.kind, u=us[0], u_lo=min(us), u_hi=max(us),
                          L_nH=round(pr["Le"] * 1e9, 4), Zf_mohm=round(abs(pr["Zf"]) * 1e3, 3),
                          basis=o.basis, src_class=o.src_class, **(parts_ or {})))
        if o.kind == "overshoot" and transfer_probe is None:
            # the hot loop's efficiency cost: its copper inductance's energy, dumped into the switch at
            # every turn-off (1/2 L I^2 per cycle), at each corner's operating current and frequency. L_loop is the
            # copper's stored energy (never negative); a zero (no copper solved) costs nothing, but the cell keeps
            # its observation: a cell left out would leave the comparison
            Lp = max(pr["Le"], 0.0)
            lv = []
            for c in range(ncp):
                val = {k[1]: v for k, v in cps[s.name][c].items()}
                lv.append(0.5 * Lp * val.get("I_pk_A", val.get("I_A", 0.0)) ** 2 * val.get("f_sw_Hz", 0.0))
            ob = O.observation(bd, o, s, lv, [0.0] * ncp)
            pk = "I_pk" if any(k[1] == "I_pk_A" for k in cps[s.name][0]) else "I"
            ob.update(id="loss.loop", unit="W", reference=dict(value=None, basis="none: a loss is priced, not bounded"),
                      label=f"hot-loop loss of {s.name}: 1/2 L_loop {pk}^2 f_sw at turn-off, L_loop {pr['Le'] * 1e9:.3g} nH "
                            f"(copper)")
            ob["scope"]["kind"] = "loop_loss"
            ob["scope"]["L_loop_H"] = pr["Le"]
            observations.append(QT.check(ob))
            # the hot loop's copper resistance at the switching frequency (the layout's share, Re Z at the
            # fundamental) carrying the loop's pulsed current: AC RMS I sqrt(D (1 - D)). The raster has no
            # skin or proximity effect, so above a few MHz this is a lower bound.
            R = pr["Rcu"] if pr.get("Rcu") is not None else max(float(pr["Zf"].real), 0.0)
            rv = []
            for c in range(ncp):
                val = {k[1]: v for k, v in cps[s.name][c].items()}
                D = min(max(val.get("D", 0.5), 0.0), 1.0)
                rv.append(val.get("I_A", 0.0) ** 2 * D * (1 - D) * R)
            ob = O.observation(bd, o, s, rv, [0.0] * ncp)
            ob.update(id="loss.loop_ac", unit="W", reference=dict(value=None, basis="none: a loss is priced, not bounded"),
                      label=f"hot-loop AC conduction loss of {s.name}: I_ac,rms^2 R_loop, R_loop {R * 1e3:.3g} mOhm "
                            f"at f_sw (board solve, fundamental; replaced per harmonic below)")
            ob["scope"]["kind"] = "loop_ac_loss"
            ob["scope"]["R_loop_ohm"] = R
            observations.append(QT.check(ob))
    if transfer_probe is None:
        observations += _ripple_observations(bd, brief, bm, net, op, srcs, obs, bands, cps, ncp, uncomputed, notes, key, nsub,
                                             log)
    else:
        from .decompose import check_probe
        check_probe(observations, sources, transfer_probe)
        notes.append("diagnostic transfer probe " + transfer_probe + ": no ripple, loop losses, DC, heat or cell windows")
    for name, where in open_cells.items():
        s = next(x for x in srcs if x.name == name)
        o = next((x for x in obs if x.kind == "overshoot" and x.meta.get("source") == name), None)
        if o is not None:
            observations += open_cell_observations(bd, o, s, [{k[1]: v for k, v in cps[name][c].items()}
                                                              for c in range(ncp)], where)
    # each switch node's capacitance in the layout (its copper to every other net and the world, in the
    # board's own stackup: haslam.excite.capacitive), charged and discharged through the switch every cycle:
    # 1/2 C V^2 f_sw lost at each hard turn-on
    # (an open cell too: its switch node's capacitance is electrostatic and needs no closed loop)
    sw_cells = {pr["s"].name: pr["s"] for pr in pairs if pr["o"].kind == "overshoot" and pr["s"].meta.get("sw")
                and sources is None}
    sw_cells.update({s.name: s for s in srcs if s.name in open_cells and s.meta.get("sw")})
    capacitive = None
    if sw_cells:
        from . import capacitive as CAP
        try:
            cpl, cworld = CAP.couplings(b, bm, bd, brief, [], log=log)
        except Exception as e:                                   # the electrostatic solve is optional here
            cpl, cworld = [], {}
            notes.append(f"switch-node capacitance not computed ({type(e).__name__}: {e})")
        capacitive = dict(couplings=[[a, n, c] for a, n, c in cpl], world={k: v for k, v in cworld.items()})
        for name, s in sw_cells.items():
            sw = s.meta["sw"]
            # the node's whole capacitance: to the world (the Maxwell row sum) plus to every other net
            C = (cworld.get(sw) or 0.0) + sum(c for a, _, c in cpl if a == sw)
            if not C:
                continue
            sv = []
            for c in range(ncp):
                val = {k[1]: v for k, v in cps[name][c].items()}
                sv.append(0.5 * C * val.get("V_V", 0.0) ** 2 * val.get("f_sw_Hz", 0.0))
            o = next(x for x in obs if x.kind == "overshoot" and x.meta.get("source") == name)
            ob = O.observation(bd, o, s, sv, [0.0] * ncp)
            ob.update(id="loss.swnode", unit="W", reference=dict(value=None, basis="none: a loss is priced, not bounded"),
                      label=f"switch-node capacitance loss of {name}: 1/2 C_sw V^2 f_sw, C_sw {C * 1e12:.3g} pF (copper)")
            ob["scope"]["kind"] = "swnode_loss"
            ob["scope"]["C_sw_F"] = C
            observations.append(QT.check(ob))
    part_power = {}
    cell_heat = []
    unknowns = []            # what the values of the parts nobody identified do to the heat band (haslam.excite.unknowns)
    tcr = {}                 # hazards: the list above (overshoot); TCR and mesh hazards append to it
    if dcp:
        # the DC band and the heat band solve the same network at f = 0: one factorization for both, handed to the
        # heat band in a holder it empties (freed before the heat band factors its own conduction network)
        sys_dc = {}                          # built by the first solve that needs it (_dc_system)
        harms += _dc_harms(dcp, bm, b, net_dc, op_dc, cps, srcs, n_corners, seed, tot, notes, log, obs_out=observations,
                           system=sys_dc)
        # the heat band runs on the rails the DC band computed (an open rail's loads left out, DC_OPEN_RAILS)
        if (dcp.loads or dcp.self_loads) and not any(n.startswith(("DC: copper open", DC_UNBALANCED))
                                                     and not n.startswith(DC_OPEN_RAILS) for n in notes):
            # part temperatures from the board's own heat flow, and each part's loss (haslam.excite.heat)
            from . import heat as HT
            from . import unknowns as UN
            unknown = [r for r in UN.rows(bd, b) if r["kind"] == "inductor"]
            kept = {} if unknown else None
            harms += HT.evaluate(bm, b, bd, dcp, P, net_dc, op_dc, cps, srcs, n_corners, seed, [0.0] * ncp, notes,
                                 intent, log=log, ledger=ledger, obs_out=observations,   # not in the legacy total
                                 power_out=part_power, system=sys_dc, tcr_out=tcr, evidence_out=cell_heat, keep=kept)
            if kept:
                t_u = time.time()
                unknowns = [dict(text=r["text"], quantity="DCR", moves=UN.heat_moves(kept, bd, dcp, r)) for r in unknown]
                log(f"unidentified inductors: the heat band at both ends of {len(unknown)} winding resistances in {time.time() - t_u:.2f}s")
            del kept
            if tcr.get("incomplete"):
                uncomputed.append("thermal")
        # the DC network and operator serve the DC and heat bands only: freed before the cells' window solves
        del sys_dc, net_dc, op_dc
    apply_tcr(harms, tcr, tot, notes, hazards)
    harms.sort(key=lambda h: -(h["u_hi"] or 0))
    hazards += bias_hazards(harms, pitch)
    hazards += stack_hz
    # each cell's hot loop at a finer pitch in a window around it: its primaries (haslam.excite.hotloop)
    cell_rows = []
    if cells and any(s.kind == "cell" for s in srcs):
        from . import hotloop as HL
        t_c = time.time()
        gp = {pr["s"].name: (pr["Le"], pr["Zf"], pr.get("Rcu")) for pr in pairs if pr["o"].kind == "overshoot"}
        cell_rows = HL.cell_rows(path, b, bd, bm, srcs, obs, cps, bands, window, n_cu, nsub=nsub,
                                 pitch=cell_pitch or HL.CELL_PITCH, global_pairs=gp, global_pitch=pitch,
                                 open_cells=open_cells, uncomputed=uncomputed, skin=cell_skin, log=log)
        log(f"cells: {len(cell_rows)} hot loops in {time.time() - t_c:.1f}s")
    # a cell whose L_loop is not positive (its row, else the board solve) is no inductance: its loss.loop and
    # overshoot.peak are marked invalid (haslam.intent leaves them unpriced, the term incomplete), never reported as values
    bad_L = {r["source"]: r["why"] for r in cell_rows if r.get("state") == "invalid"}
    rowed = {r["source"] for r in cell_rows if r.get("state") in ("ok", "invalid")}
    for pr in pairs:
        if pr["o"].kind == "overshoot" and pr["s"].name not in rowed and pr["Le"] <= 0:
            bad_L[pr["s"].name] = (f"L_loop {pr['Le'] * 1e9:.4g} nH at the edge band is not an inductance: no copper "
                                   f"stores the cell's current")
    for ob in observations:
        if ob["id"] in ("loss.loop", "overshoot.peak") and ob["scope"].get("source") in bad_L and not ob.get("open"):
            ob["invalid"] = bad_L[ob["scope"]["source"]]
    for name, why in sorted(bad_L.items()):
        notes.append(f"{name}: {why}: loss.loop and overshoot.peak not reported")
    # a cell the brief found but the circuit could not excite (no switch found, no pad on its bus) gets a row saying so:
    # never silently absent from the cells a comparison counts
    have = {r["source"] for r in cell_rows} | {s.name for s in srcs if s.kind == "cell"}
    for st in brief.get("structures") or []:
        if st.get("kind") != "commutation_cell" or f"cell:{st.get('id')}" in have:
            continue
        why = next((a for a in bd.assumptions if a.startswith(f"{st.get('id')}:")), "not excited")
        cell_rows.append(dict(cell=st.get("id"), source=f"cell:{st.get('id')}", state="not_computed", why=why))
        notes.append(f"cell:{st.get('id')}: not evaluated: {why}")
    # every cell's AC loop loss as a sum over harmonics with skin and proximity crowding: R(f) from its window where it
    # has a refined one, else from the board solve at f_sw, 3 f_sw, 5 f_sw with the skin correction (_board_R_rows)
    from . import hotloop as HL
    rows_by = {r["source"]: r for r in cell_rows}
    for ob in [x for x in observations if x["id"] == "loss.loop_ac" and not x.get("open")]:
        name = ob["scope"].get("source")
        row = rows_by.get(name)
        if row and row.get("state") == "ok" and (row.get("window") or {}).get("refined"):
            hs, why, where = row["R_harmonics"], None, "cell window"
        else:
            s_ = next(x for x in srcs if x.name == name)
            hs, why = _board_R_rows(bd, bm, net, op, s_, bands[name]["fund"], key, nsub)
            where = "board solve"
        if why and why != "open copper":
            notes.append(f"{name}: loss.loop_ac not computed ({why})")
            uncomputed.append(f"harmonics:{name}")
            observations.remove(ob)
            continue
        Rf = HL.r_of_f(dict(R_harmonics=hs)) if hs else None
        if Rf is None:
            notes.append(f"{name}: loss.loop_ac per harmonic not computed (the harmonic solves are unavailable); the "
                         f"fundamental's R without skin stands (a lower bound)")
            ob["label"] += " [fundamental only, no skin: harmonic solves unavailable]"
            continue
        vals = []
        for c in range(ncp):
            val = {k[1]: v for k, v in cps[name][c].items()}
            vals.append(HL.ac_loop_loss(val.get("I_A", 0.0), min(max(val.get("D", 0.5), 0.0), 1.0),
                                        val.get("f_sw_Hz", 0.0), val.get("t_i_s", 0.0), Rf) if val.get("f_sw_Hz") else 0.0)
        ob["values"] = vals
        ob["scope"]["R_loop_ohm"] = hs[0]["R_mohm"] * 1e-3
        ob["scope"]["R_harmonics_mohm"] = [h["R_mohm"] for h in hs]
        ob["scope"]["R_from"] = where
        ob["label"] = (f"hot-loop AC conduction loss of {name}: sum over harmonics of I_n^2 R_loop(n f_sw) with skin and "
                       f"proximity crowding, R_loop {hs[0]['R_mohm']:.3g} mOhm at f_sw, {hs[-1]['R_mohm']:.3g} at "
                       f"{hs[-1]['n']} f_sw ({where})")
        QT.check(ob)
    cap_implausible_losses(observations, cps, notes)
    # each cell's parasitic ring: its copper loop with the switch node's capacitance
    rings = []
    for pr in pairs:
        if pr["o"].kind == "overshoot":
            C = P[pr["s"].name].get("C_sw")
            if C is not None and pr["Le"] > 0:
                fr = [1 / (2 * math.pi * math.sqrt(pr["Le"] * c)) for c in (C.hi, C.typ, C.lo)]
                rings.append(dict(cell=pr["s"].name, L_copper_nH=round(pr["Le"] * 1e9, 3),
                                  f_ring_MHz=[round(x / 1e6) for x in fr]))
    if loops:
        observations = [ob for ob in observations if ob["id"] in SCOPE_KINDS]
        notes.append(f"scope losses: only {', '.join(SCOPE_KINDS)} are evaluated; other sources and observers are "
                     f"not solved")
    bad = [ob for ob in observations if ob.get("implausible")]
    if bad:
        notes.append(f"{len(bad)} observation(s) implausible, left for haslam.intent to report unpriced: "
                     f"{bad[0]['label']}: {bad[0]['implausible']}")
    inside = [s.meta["cell"] for s in srcs if s.kind == "cell" and "t_ov" not in P[s.name]]
    if inside:
        notes.append(f"switching loss of {', '.join(inside)}: the current's commutation and the node's charge; the voltage's transition "
                     f"at the gate's plateau is left out, since no gate charge of the switch is known")
    if any(n.startswith(DC_VOID) for n in notes):
        uncomputed.append("dc")
    for ob in observations:              # every value as finally reported (TCR, harmonics and caps applied) is typed
        QT.check(ob)
    # a limit that some of the parts an estimate stands for keep and others break
    for ob in observations if parts else ():
        if part := parts.holds(ob.get("u") or [0.0]):
            ob["possible_parts"] = part
    # in production a value its type forbids marks its observation invalid (haslam.excite.quantity.check): listed once
    bad = [ob for ob in observations if ob.get("invalid_why")]
    if bad:
        notes.append(f"{len(bad)} observation(s) fail their type, marked invalid and left unpriced (haslam.excite.quantity): "
                     + "; ".join(ob["invalid_why"] for ob in bad[:8]) + (" ..." if len(bad) > 8 else ""))
    # A module with no exposed switch pin has only a measurable input port.
    # Preserve its copper objectives but identify the boundary in every report.
    ports = {s.name for s in srcs if s.meta.get("external_port")}
    for ob in observations:
        if ob.get("scope",{}).get("source") in ports:
            ob["scope"]["external_port"] = True
            ob["label"] = "Module input port only. "+ob["label"]
    for row in cell_rows:
        if row.get("source") in ports:
            row["external_port"] = True
    result = dict(board=src_path, pitch=pitch, window=window, seconds=round(time.time() - t0, 1), seed=seed,
                total=totals(tot, uncomputed),
                ledger=ledger.rows(), questions=_questions(ledger, dcp, PA.assumed_bus_questions(P, brief, bd, harms, bus_limits), brief, intent) + M.inductance_questions(bd),
                dc_open_rails=(getattr(dcp, "open_rails", None) or {}) if dcp else {},
                rules=dict(source=rules["source"], files=[str(f) for f in rules["files"]]),
                bands={k: v for k, v in bands.items()}, rings=rings, bus_limits=bus_limits,
                open_cells=[dict(source=k, why=v) for k, v in sorted(open_cells.items())], cells=cell_rows, drc=drc_src,
                scope=scope,
                observers=[dict(name=o.name, kind=o.kind, bound=o.bound, basis=o.basis) for o in obs],
                harms=harms, observations=observations, hazards=hazards, mesh=mesh_rep,
                corners={s.name: [{k[1]: v for k, v in cp.items()} for cp in cps[s.name]] for s in srcs},
                capacitive=capacitive, added_parts=added, base_passives=passives,
                partial=(dict(sources=sorted(sources), transfer_probe=transfer_probe) if transfer_probe is not None
                         else dict(sources=sorted(sources)) if sources is not None else None),
                part_power_W={k: round(v, 6) for k, v in sorted(part_power.items())},
                cell_heat=cell_heat,
                solver_stats=solver_stats,
                notes=notes + [f"pad {p}: not in the copper model" for p in missing][:20],
                 **(dict(unknowns=unknowns) if unknowns else {}),
                 assumptions=bd.assumptions, stackup=dict(source=b.stackup.source, gaps_mm=list(b.stackup.gaps),
                                                          cu_source=b.stackup.cu_source, cu_mm=list(b.stackup.cu_thickness)),
                pins=(intent or {}).get("pins") or None, **(dict(named_parts=named) if named else {}))
    return finish(result, plan)



def _ring_report(pr, vals, volts, simple, Pc, holds_to):
    """(the observation's `ring`, hazards, notes) of a cell's own loop. ring: how it was estimated, its share of the switch's rating and
    whether rating and bus are known. A finding needs a known rating, and with an assumed bus it must hold at the lowest voltage of the assumed
    range; what an assumption alone would make of it is a note that names the fact to state."""
    s, est = pr["s"], pr["s"].meta.get("ring") or {}
    known, cell = PA.bus_known(Pc), s.meta.get("cell")
    bus = [abs(x.get("V_V") or 0.0) for x in vals]
    # what bus and ring come to, whatever part of it is priced (a bus past the rating counts its ring only: HA.rating_u)
    share, rated = [(b + r) / HA.v_abs_at(x) for b, x, r in zip(bus, vals, volts)], "V_max" in Pc
    share, va = (share[0], max(share)), HA.v_abs_at(vals[0])
    alone = max(b / HA.v_abs_at(x) for b, x in zip(bus, vals))
    ratio = Pc.get("V_abs_per_bus")
    objects = sorted({r for r in (O._ref(s.pa), O._ref(s.pb)) if r})
    settle = est.get("settle") or ""
    rep = dict(form="charge" if est.get("model") else "simple", basis=est.get("basis"), missing=est.get("missing") or [], model=est.get("model"),
               L_loop_H=pr["Le"], simple_V=simple, share_typ=round(share[0], 4), share_top=round(share[1], 4),
               V_abs=round(va, 4), V_abs_source=Pc["V_max"].source if rated else "assumed",
               V_abs_interval=[Pc["V_max"].lo, Pc["V_max"].hi] if rated else [round(k * abs(Pc["V"].typ), 4) for k in (ratio.lo, ratio.hi)] if ratio else None,
               V_bus_source="known" if known else "assumed", settle=settle)
    hz, notes, state = [], [], []
    if not known:
        state.append(f"the bus voltage (nets.{s.meta.get('bus')}.V_V or cells.{cell}.V_V)")
    if not rated:
        state.append(f"the switch's rating (cells.{cell}.v_sw_max_V)")
    if rated:
        at, v = vals, volts
        if not known:
            at = HA.at_bus(vals, min(abs(Pc["V"].lo), abs(Pc["V"].hi)))
            v = [HA.ring_volts(est, pr["Zf"], pr["Le"], x)[0] for x in at]
        h = HA.overshoot_hazard(s.name, objects + [s.meta.get("sw") or s.a], at, v, bus_known=known, estimate=est.get("basis") or "",
                                settle="; ".join([*("state " + x for x in state), settle]))
        hz = [x for x in (h, HA.supply_hazard(s.name, objects, vals, known, holds_to)) if x]
    if not hz and max(share) <= 1:
        notes.append(f"{s.name}: bus and ring take {share[0]:.2f} (typical) and {share[1]:.2f} (top) of the switch's {va:g} V rating "
                     f"({'known' if rated else 'assumed'}): no cost up to the rating"
                     + (f"; near the limit: above {CR.OVERSHOOT_DERATE:.0%} of it, the line to design for" if max(share) > CR.OVERSHOOT_DERATE else ""))
    elif not hz and state:
        notes.append(f"{s.name}: ring not judged: bus and ring come to {share[0]:.2f} (typical) and {share[1]:.2f} (top) of a {va:g} V rating, but "
                         f"{'the bus and the rating are' if len(state) > 1 else 'the bus is' if not known else 'the rating is'} assumed; state "
                         + " and ".join(state)
                     + (f". At the top of the bus's range the bus alone is {alone:.2f} of the rating; there the price counts the ring only" if alone > 1 else ""))
    return rep, hz, notes


def own_input_pin(o, s, cell_parts):
    """True for the pair (a supply observer at the switching device on that cell's bus net, that cell as
    the aggressor). The voltage there is the cell's own hot-loop voltage, L_loop di/dt between its input pin and its
    ground pin: the quantity the cell's overshoot observation judges against the switch's rating. A converter's input
    pin has no logic noise margin for the 5 %-of-rail supply criterion to protect; read as a supply victim too, one
    effect was counted twice, and only on boards where the input net is a recognised rail. Another aggressor's noise at
    that pin is still observed. A separate controller on the same rail sees a different transfer impedance."""
    if o.kind != "supply" or s.kind != "cell":
        return False
    ref = o.meta.get("ref")
    if o.meta.get("rail") != s.meta.get("bus") or ref not in (cell_parts.get(s.meta.get("cell")) or ()):
        return False
    terminals = {O._ref(getattr(s, key, None)) for key in ("pa", "pb")} - {None}
    return not terminals or ref in terminals


def _questions(ledger, dcp, buses=None, brief=None, intent=None):
    """The ledger's priors (what the commander could supply); a connector export the DC plan assumed at 1 % of
    its rating carries the push-back's fields (haslam.excite.dc.export_questions: kind, field, assumed_A, ask), and so
    does a converter stage's assumed load (dc.assumed_load_questions: kind assumed_load, its value, basis, field). A switch's
    on-resistance and capacitance and a diode's capacitance and forward drop, estimated from what little the text says, carry the facts that
    settle them (`settled_by`): of a diode whose text does not even tell its kind, the part number.
    buses: haslam.excite.params.assumed_bus_questions, listed first."""
    from .beliefs import recorded
    from .unknowns import settled_by
    text = part_texts(brief, intent) if brief else {}
    ref = {u: p["ref"] for u, p in brief["parts"].items()} if brief else {}
    of_diode = lambda r: [] if recorded(text.get(r, "")) else settled_by(r, text.get(r, "")) or [f"facts.parts.{r}.mpn"]
    by = {}
    for st in (brief or {}).get("structures") or []:
        c = ref.get(st.get("controller")) if st.get("kind") == "commutation_cell" else None
        said = settled_by(c, text[c]) if c else []
        if said:
            by.update({(st["id"], "C_sw_F"): said, (st["id"], "R_on_ohm"): said, (f"heat:{c}", "R_on_ohm"): said})
        for q in PA.switch_fets(st, brief).values() if st.get("kind") == "commutation_cell" else ():         # switches outside the controller
            if of_q := settled_by(q["ref"], text[q["ref"]]):
                said = said + of_q
                by.update({(st["id"], "C_sw_F"): said, (st["id"], "R_on_ohm"): said, (f"heat:{q['ref']}", "R_on_ohm"): of_q})
        csw, rect = ledger.get(st.get("id"), "C_sw_F"), next((ref[u] for u, _ in st.get("loop") or [] if u in ref and brief["parts"][u].get("kind") == "diode"), None)
        if rect and csw and "rectifier C_j" in csw.basis:
            by[st["id"], "C_sw_F"] = said + of_diode(rect)
    by.update({(p.subject, p.name): of_diode(p.subject.partition(":")[2]) for p in ledger.flagged() if p.name == "V_f_V" and brief})
    by = {k: v for k, v in by.items() if v}
    ex = DC.export_questions(dcp) if dcp else {}
    ex.update(DC.assumed_load_questions(dcp) if dcp else {})
    ex.update(buses or {})
    return [dict(dict(subject=p.subject, name=p.name, lo=p.lo, hi=p.hi, unit=p.unit, basis=p.basis),
                 **ex.get((p.subject, p.name), {}), **({"settled_by": by[p.subject, p.name]} if (p.subject, p.name) in by else {}))
            for p in sorted(ledger.flagged(), key=lambda p: (p.subject, p.name) not in (buses or {}))]


# observer kinds whose pairs keep their pickup by pads (`transfer` with dv): haslam.intent.advise's circuit what-ifs
WHATIF_KINDS = ("victim", "supply")
DV_MIN = 1e-6            # A per A of port current: pads below it in the full pattern carry none of the pickup


def transfer(J, v, v_ideal, f, z):
    """One (observer, aggressor) pair's band as haslam.intent.advise reads it: f, the pair's transfer z (V per A,
    the layout's share), and each pad's layout share of the potential dv = v - v_ideal where the observer's full
    ideal-copper pattern J carries current. sum(J dv) (zj) is the same transfer in the circuit's pad form: the
    advisor scales z by the ratio of that sum with a changed circuit to it with this one."""
    out = dict(f_Hz=f, z=[float(z.real), float(z.imag)])
    if J is None:                    # an observer the advisor edits no circuit for (overshoot): z alone
        return out
    dv = {p: v[p] - v_ideal.get(p, 0.0) for p, j in J.items() if abs(j) > DV_MIN and p in v}
    zj = sum(J[p] * d for p, d in dv.items())
    out.update(zj=[float(zj.real), float(zj.imag)], dv={p: [float(d.real), float(d.imag)] for p, d in dv.items()})
    return out


def add_part(bd, spec):
    """A hypothetical part between two existing pads ("C:U101.9:U101.17:2.2n", "R:...:10k"): a capacitor
    with its size's ESL and an MLCC's ESR (0402 unless a size is given), or a resistor, in bd.circuit with no
    copper of its own (its pads are the named pads). "C:PA:PB:10u:1206:X5R" names the package and dielectric:
    the capacitor then takes that size's ESL and haslam's DC-bias loss at the nets' voltage (as
    haslam.excite.models builds a placed one). Returns the part as a dict for the evaluation's record."""
    from haslam.circuit import values as V
    f = spec.split(":")
    if len(f) < 4:
        raise ValueError(f"add_part {spec}: KIND:PAD_A:PAD_B:VALUE[:SIZE[:DIELECTRIC]]")
    kind, pa, pb, val = f[:4]
    size = f[4] if len(f) > 4 else None
    diel = f[5].upper() if len(f) > 5 else None
    na, nb = bd.net_of.get(pa), bd.net_of.get(pb)
    if na is None or nb is None:
        raise ValueError(f"add_part {spec}: pad {pa if na is None else pb} is not on the board")
    name = f"whatif:{kind}:{pa}-{pb}"
    n = sum(1 for e in bd.circuit.elems if e.name == name or e.name.startswith(name + "#"))
    if n:
        name = f"{name}#{n + 1}"
    if kind.upper() == "C":
        C = V.capacitance(val)
        if not C:
            raise ValueError(f"add_part {spec}: capacitance '{val}' unread")
        m = M.ceramic(C, M._bias(bd, na, nb) if size else None, size or "0402", diel=diel)      # no size: no bias loss either
        esl, k = m["ESL"], m["k"]
        bd.circuit.z(name, na, nb, M._rlc(m["ESR"], esl, C * k), pa, pb, "C")
        return dict(kind="C", pads=[pa, pb], nets=[na, nb], F=C, bias_factor=round(k, 4), esl_H=esl, spec=spec)
    if kind.upper() == "R":
        R = V.resistance(val)
        if R is None:
            raise ValueError(f"add_part {spec}: resistance '{val}' unread")
        bd.circuit.z(name, na, nb, M._rl(max(R, 1e-4), 0.5e-9), pa, pb, "R")
        return dict(kind="R", pads=[pa, pb], nets=[na, nb], ohm=R, spec=spec)
    raise ValueError(f"add_part {spec}: kind '{kind}' is C or R")


def _two_pad(bd, ref):
    """The circuit element of a two-pad part (named by its ref), or a ValueError naming the parts."""
    es = [e for e in bd.circuit.elems if e.name == ref and e.pa and e.pb]
    if not es:
        raise ValueError(f"{ref}: no two-pad part of that name in the circuit")
    return es[0]


def _part_text(b, ref):
    """(package size, part text) of a footprint, for a re-valued capacitor's ESL and dielectric."""
    from haslam.circuit import values as V
    fp = next((f for f in b.footprints if f.ref == ref), None) if b is not None else None
    if fp is None:
        return None, ""
    return V.package(fp.lib_id).size, V.part_text(fp.value, fp.lib_id, fp.fields)


def apply_edit(bd, b, spec):
    """One circuit edit (the what-ifs haslam.intent.advise estimates, checked by a full solve), in bd.circuit:

        add:C:PAD_A:PAD_B:VALUE    a part between two existing pads, no copper of its own (add_part)
        remove:REF                 the part out of the circuit; its pads and copper stay
        series:REF:R               a resistor in series with a two-pad part, in the part's place (an RC
                                   branch on the same pads: RFF in series with a feed-forward capacitor)
        value:REF:VALUE            a two-pad capacitor or resistor re-valued (its package's ESL, MLCC ESR,
                                   DC-bias loss as haslam.excite.models builds it)
        model:REF:ESR=OHM:ESL=H:k=RATIO    a capacitor with these values in place of the estimated ones (k: C at its bias over
                                   the nominal C); those not named stay
        move:REF:PAD_A:PAD_B       the part re-attached at two other pads of the same nets, no copper of
                                   its own (a part placed at those pins)
    Returns the edit as a dict for the evaluation's record."""
    from haslam.circuit import values as V
    op, _, rest = spec.partition(":")
    if op == "add":
        return dict(add_part(bd, rest), edit=spec)
    if op == "remove":
        n0 = len(bd.circuit.elems)
        bd.circuit.elems = [e for e in bd.circuit.elems if not (e.name == rest or e.name.startswith(rest + ":"))]
        if len(bd.circuit.elems) == n0:
            raise ValueError(f"remove {rest}: no such part in the circuit")
        return dict(removed=rest, edit=spec)
    f = rest.split(":")
    e = _two_pad(bd, f[0])
    if op == "series":
        R = V.resistance(f[1])
        if R is None:
            raise ValueError(f"series {spec}: resistance '{f[1]}' unread")
        z0 = e.z
        e.z = (lambda z0, R: (lambda w: z0(w) + R + 1j * w * 0.5e-9))(z0, R)
        if e.par.get("R"):                  # a new dict: a what-if's copy of the element shares the old one (haslam.intent.advise)
            e.par = dict(e.par, R=tuple(x + R for x in e.par["R"]), R_basis=f"{e.par['R_basis']}; {R:g} ohm in series by the edit {spec}")
        return dict(series=f[0], ohm=R, edit=spec)
    if op == "value":
        if e.kind == "C":
            C = V.capacitance(f[1])
            if not C:
                raise ValueError(f"value {spec}: capacitance '{f[1]}' unread")
            size, text = _part_text(b, f[0])
            # the new value in the old body: its dielectric and rated voltage hold, its part number does not
            volts = V.rated_voltage(text)
            m = M.ceramic(C, M._bias(bd, e.a, e.b), size, f"{volts:g}V" if volts else "", M.dielectric(text))
            k = m["k"]
            e.z = M._rlc(m["ESR"], m["ESL"], C * k)
            return dict(value=f[0], F=C, bias_factor=round(k, 4), edit=spec)
        R = V.resistance(f[1])
        if R is None:
            raise ValueError(f"value {spec}: '{f[1]}' unread for {e.kind or 'part'} {f[0]}")
        R = max(R, M.R_MIN)
        e.z = M._rl(R, 0.5e-9)
        if e.par.get("R"):
            e.par = dict(e.par, R=(R,) * 3, R_source="intent", R_basis=f"the edit {spec}")
        return dict(value=f[0], ohm=R, edit=spec)
    if op == "model":
        if e.kind != "C" or "C_nominal" not in e.par:
            raise ValueError(f"model {spec}: {f[0]} is no capacitor of the circuit")
        new = {k: float(v) for k, _, v in (x.partition("=") for x in f[1:])}
        if set(new) - {"ESR", "ESL", "k"}:
            raise ValueError(f"model {spec}: use ESR, ESL and k")
        C = e.par["C_nominal"] * new["k"] if "k" in new else e.par["C"]
        e.par = dict(e.par, C=C, **{k: v for k, v in new.items() if k != "k"})
        e.z = M._rlc(e.par["ESR"], e.par["ESL"], C)
        return dict(model=f[0], **new, edit=spec)
    if op == "move":
        pa, pb = f[1], f[2]
        na, nb = bd.net_of.get(pa), bd.net_of.get(pb)
        if {na, nb} != {e.a, e.b}:
            raise ValueError(f"move {spec}: {pa} ({na}) and {pb} ({nb}) are not on {f[0]}'s nets {e.a}, {e.b}")
        e.pa, e.pb = (pa, pb) if na == e.a else (pb, pa)
        return dict(moved=f[0], pads=[e.pa, e.pb], edit=spec)
    raise ValueError(f"edit '{spec}': use add, remove, series, value, model or move (haslam.excite.evaluate.apply_edit)")


def _dc_system(holder, op):
    """The DC system shared by the DC and heat bands, built on first use (a board whose DC band solves nothing
    never builds one) and kept in the holder for the heat band, which empties it."""
    if "sys" not in holder:
        from haslam.em import solve as ES
        holder["sys"] = ES.System(op, 0.0)
    return holder["sys"]


def _edge_loops(bd, bm, base, tpad, srcs, bands, solved, cell_names, log):
    """{cell: L_loop (H)}: each cell's copper inductance at its edge band, the stored magnetic energy I^H L I per A^2
    of its current (haslam.em.solve.stored_inductance) with the capacitors at their edge model (Circuit.edge_model: ESR
    and ESL, above self-resonance, as at the switching edge). Never negative, and no resonance of the capacitor network
    enters it. The layout's share Im z / w with the capacitors' C is no inductance there: a small ceramic still below
    its self-resonance at f_e beside a big one above it is a tank the copper tunes, and its reactive energy swung the
    share to -3.5 nH (murex's buck, 100 nF beside 2 x 22 uF, at 10 MHz on a connected layout) and pulled it to a
    third of its value at f_sw on another board (markwestbroek's U6: 3.3 nH at 10 MHz, 9.4 at f_sw, 9.8 at 5 MHz).
    Cells whose edge band was not solved or is open get none (their share stands)."""
    from haslam.em import solve as ES
    from .circuit import lump_into
    want = [s for s in srcs if s.name in cell_names and (s.name, "edge") in solved
            and solved[(s.name, "edge")][0] is not None]
    if not want:
        return {}
    t0 = time.time()
    hc = bd.circuit.edge_model()
    ac = bm.m.lumped
    bm.m.lumped = list(base)
    try:
        lump_into(hc, tpad, lambda a, c, zf, nm: bm.m.part(a, c, name=nm, zf=zf))
        net = ES.Network(bm.m)
    finally:
        bm.m.lumped = ac
    op = ES.Operator(net)
    out = {}
    for f in sorted({bands[s.name]["edge"] for s in want}):
        ss = [s for s in want if bands[s.name]["edge"] == f]
        injs = [{p: j for p, j in hc.solve(f, [s])[s.name]["Ja"].items() if p in bm.m.terminals} for s in ss]
        for s, (v, info) in zip(ss, ES.potentials_many(bm.m, injs, f, net=net, op=op, light=True,
                                                       leak=[CELL_LEAK] * len(ss))):
            if v is not None and info.get("converged", True) and info.get("I") is not None:
                out[s.name] = ES.stored_inductance(net, op, info["I"])
    log(f"cells' edge loops (capacitors at ESR + ESL): {len(out)} in {time.time() - t0:.1f}s")
    return out


def _band_start(prev, inj, f, n_br):
    """A source's solution at an earlier band as the start of its solve at f: its branch currents scaled by the
    injections' ratio (least squares over the terminals), its node potentials by that and f / f_prev too (above a
    few MHz the copper is inductive: the same currents' voltages grow with frequency). None without one."""
    if prev is None or not np.isfinite(f) or f <= 0:
        return None
    f0, inj0, x = prev
    if not np.isfinite(f0) or f0 <= 0:
        return None
    ts = [t for t in inj if t in inj0]
    den = sum(abs(inj0[t]) ** 2 for t in ts)
    if not ts or den == 0:
        return None
    c = sum(inj[t] * np.conj(inj0[t]) for t in ts) / den
    out = np.array(x, complex) * c
    out[n_br:] *= f / f0
    return out


def _solver_row(f, results, seconds, band=None):
    """One band's solver statistics: right-hand sides, COCG iterations, factorization and total time."""
    its = sorted(int(info.get("iters", 0)) for _, info in results)
    tf = next((info.get("t_factor") for _, info in results if info.get("t_factor") is not None), None)
    return dict(band=band or ("dc" if f == 0 else "ac"), f_Hz=f, rhs=len(results), iters_min=its[0], iters_med=its[len(its) // 2],
                iters_max=its[-1], t_factor_s=round(tf, 2) if tf is not None else None, t_total_s=round(seconds, 2))


def _solver_line(r):
    f = "DC" if r["f_Hz"] == 0 else f"{r['f_Hz'] / 1e6:g} MHz"
    return (f"{r['band']} {f}: {r['rhs']} rhs, COCG iterations {r['iters_min']}/{r['iters_med']}/{r['iters_max']} "
            f"(min/median/max), factor {r['t_factor_s']} s, total {r['t_total_s']} s")


def _circuit_closes(bd, lumped):
    """closes(pattern): whether an observer's pattern balances on every group of nets the circuit's parts join, i.e.
    would with every net routed. One that does not (a common-mode pair across an isolation barrier, the supply of a
    regulator without a ground pin) is open in every layout of the board, so it says nothing about this one's copper."""
    up = {}

    def root(n):
        while up.get(n, n) != n:
            n = up[n]
        return n
    for e in bd.circuit.elems if lumped else ():
        if e.pa and e.pb:
            up[root(bd.net_of.get(e.pa))] = root(bd.net_of.get(e.pb))

    def closes(J):
        bal = {}
        for p, j in J.items():
            r = root(bd.net_of.get(p))
            bal[r] = bal.get(r, 0) + j
        return all(abs(b) <= CELL_LEAK * max(map(abs, J.values())) for b in bal.values())
    return closes


def _open_observer(net, patterns, missing, net_of):
    """Why an observer's adjoint pattern(s) cannot be read against a copper solve, or None: a pad outside the
    copper model, or a piece of copper its unit current enters with no way out (haslam.em.solve.open_pattern). A
    circuit's own leak (a divider or a small capacitor carrying under CELL_LEAK of it to another net) is no open."""
    from haslam.em import solve as ES
    for J in patterns:
        out = sorted(p for p, j in J.items() if p in missing and abs(j) > CELL_LEAK * max(map(abs, J.values())))
        if out:
            return f"pads outside the copper model ({', '.join(out[:6])})"
        info = ES.open_pattern(net, {p: j for p, j in J.items() if p in net.term_node}, CELL_LEAK)
        if info["unbalanced"]:
            return open_note(info, net_of)
    return None


def open_note(info, net_of=None):
    """The copper pieces a pattern's current cannot leave (haslam.em.solve.open_islands), the largest first:
    the current, the nets and a few terminals of each."""
    out = []
    for isl in info["open_islands"][:3]:
        nets = sorted({(net_of or {}).get(t, "?") for t in isl["terms"]})
        out.append(f"{abs(isl['current']):.3g} A enters {' + '.join(nets[:3])} ({', '.join(isl['terms'][:4])}"
                   f"{', ...' if len(isl['terms']) > 4 else ''}) with no way out")
    more = len(info["open_islands"]) - 3
    return "; ".join(out) + (f"; {more} more pieces" if more > 0 else "")


def totals(tot, uncomputed=()):
    """The per-corner total and quantiles, available only when every required source and band has a value."""
    if uncomputed:
        return dict(complete=False, not_computed=list(uncomputed), robust=None, typical=None, p90=None, worst=None,
                    best=None)
    ts = sorted(tot)
    return dict(complete=True, robust=round(HA.robust(tot)[0], 2), typical=round(tot[0], 2),
                p90=round(ts[int(0.9 * (len(ts) - 1))], 2), worst=round(max(tot), 2), best=round(min(tot), 2))


def print_total(t):
    if not t.get("complete", True):
        print(f"total harm: NOT COMPUTED for {', '.join(t['not_computed'][:6])}; "
              "this board has no score (see the evaluation notes)")
        return
    print(f"total harm: robust {t['robust']} (mean of the worst {HA.WORST_SHARE:.0%} of corners), typical {t['typical']}, "
          f"90% of corners below {t['p90']}, worst {t['worst']}, best {t['best']}")
    if t.get("uncertain"):
        print("total harm: UNCERTAIN: the reduced model did not converge to its tolerance (see the notes)")


# the DC band's notes that void the score: an open flow, or load/source currents left out of the copper
DC_UNBALANCED = "DC: the plan's current does not balance"
DC_VOID = ("DC: copper open", "DC: pads outside the copper model", DC_UNBALANCED)
# copper open on some rails only: their loads are left out and the other rails computed (the note starts with
# "DC: copper open", so the total stays incomplete); the band is dropped whole only when no load is left
DC_OPEN_RAILS = "DC: copper open on"
OPEN_PASSES = 8          # solves at most: each pass leaves out the loads of the open pieces it found


def _source_pads(dcp, net_of):
    """{pad: net} of the feeds' pads where current enters or leaves a rail from its source: outputs, entries and
    grounds."""
    out = {}
    for r, f in dcp.feeds.items():
        for t in (f.get("out") or []) + (f.get("entry") or []) + (f.get("gnd") or []):
            if net_of.get(t):
                out[t] = net_of[t]
    return out


def joined_pieces(dcp, info, net_of, injs):
    """Groups of open copper pieces that a source joins off the board: [[(piece terms, its source pads), ...]].
    A group is the open pieces of one net that each hold source pads of that net (a connector's or module's pins on
    one rail or ground, each pin in its own piece of the board's copper) when their imbalances cancel at every
    corner: the source's current is right, only its split over its pads (equal, by pad) is not. cmnybo chip-lcd-dip:
    its CHIP module's +3V3 pins P1.5 and P1.49 each reach one half of the board's +3V3, its ground pins P1.12 and P1.39
    a piece of ground of their own; the DC band was void as copper open."""
    src = _source_pads(dcp, net_of)
    by = {}
    for isl in info.get("open_islands") or []:
        nets = frozenset(net_of.get(t) for t in isl["terms"])
        S = [t for t in isl["terms"] if src.get(t) in nets]
        if S and len(nets) == 1:
            by.setdefault(nets, []).append((tuple(isl["terms"]), tuple(S)))
    out = []
    for g in by.values():
        if len(g) < 2:
            continue
        ok = True
        for inj in injs:
            tot = sum(inj.get(t, 0.0) for terms, _ in g for t in terms)
            big = max((abs(v) for v in inj.values()), default=1.0) or 1.0
            ok &= abs(tot) <= 1e-6 * big
        if ok:
            out.append(g)
    return out


def rejoin(inj, joined):
    """inj with each joined piece's source pads carrying that piece's own net demand (joined_pieces): the source's
    total is unchanged (the group's imbalances cancel)."""
    if not joined:
        return inj
    inj = dict(inj)
    for g in joined:
        for terms, S in g:
            d = -sum(inj.get(t, 0.0) for t in terms)
            for t in S:
                inj[t] = inj.get(t, 0.0) + d / len(S)
    return inj


UNPOWERED_NOTE = "no forward supply at the load (its rail copper reaches it only through parts off the rail)"


def unpowered_loads(dcp, res):
    """The loads that no forward voltage reaches in any corner of a balanced DC solve (haslam.excite.dc.unpowered_loads)."""
    out = []
    for V, info in res:
        out += [ld for ld in DC.unpowered_loads(dcp, V, info) if not any(ld is x for x in out)]
    return out


def open_loads(dcp, info, net_of):
    """(loads, rails) an open DC solve leaves out. An open piece of copper that holds none of its rail's source pads
    (the feed's output, or for a ground piece the feeds' ground pads) is cut off its source: the loads with a pad in
    it are left out, and so are the loads on rails fed from it (a regulator whose input pad lies in it). The loads
    in the source's own piece stay (their current then balances there). Without such a piece, every load on the
    open pieces' rails (on them, fed from them or returning into them) is left out. ([], []) when none: the band
    is then not computed."""
    src = {}                                    # pad -> rails it sources (feed outputs; feed grounds for grounds)
    for r, f in dcp.feeds.items():
        for t in (f.get("out") or []) + (f.get("entry") or []):
            src.setdefault(t, set()).add(r)
        for t in f.get("gnd") or []:
            src.setdefault(t, set()).add(net_of.get(t))
    cut, fed_from = set(), set()                # pads in pieces cut off their source; rails whose feed input is cut
    for isl in info.get("open_islands") or []:
        ts = set(isl["terms"])
        if any(src.get(t, set()) & {net_of.get(t)} for t in ts):
            continue
        cut |= ts
        fed_from |= {r for r, f in dcp.feeds.items() if ts & set(f.get("inp") or [])}
    out = []
    if cut or fed_from:
        for ld in dcp.loads:
            chain = set(DC._chain(dcp, ld["rail"]))
            if cut & (set(ld.get("sup") or []) | set(ld.get("gnd") or [])) or chain & fed_from:
                out.append(ld)
    if not out:
        terms = {t for isl in info.get("open_islands") or [] for t in isl["terms"]}
        nets = {net_of.get(t) for t in terms} - {None} - set(dcp.grounds)
        bad = {n for n in nets if n in dcp.feeds or any(ld["rail"] == n for ld in dcp.loads)}
        for ld in dcp.loads:
            chain = set(DC._chain(dcp, ld["rail"])) | {ld["rail"]} | ({ld["ret"]} if ld.get("ret") else set())
            # a ground piece that holds a source's ground pad too (a connector's return split from its loads'):
            # the loads returning into it
            if chain & bad or terms & set(ld.get("gnd") or []):
                out.append(ld)
    return out, sorted({ld["rail"] for ld in out})


def _dc_harms(dcp, bm, b, net_dc, op_dc, cps, srcs, n_corners, seed, tot, notes, log, ac_copper=None, obs_out=None,
              system=None):
    """The DC band's harms (haslam.excite.dc) at every corner, added into the per-corner totals `tot`. A
    corner's cells take the values of the same corner of their switching harms (one operating point).
    ac_copper: the switching harmonics' copper loss per corner (W), counted with the DC copper loss.
    obs_out: a list the band's observations (haslam.intent: physical values per corner) are appended to."""
    from haslam.em import solve as ES
    from .beliefs import corners, n_points
    t0 = time.time()
    ncp = n_points(n_corners)
    own = corners(dcp.params, n=n_corners, seed=seed + 1) if dcp.params else [{} for _ in range(ncp)]
    cvs = []
    for c in range(ncp):
        cv = dict(own[c])
        for s in srcs:
            if s.kind == "cell":
                cv[s.name] = {k[1]: v for k, v in cps[s.name][c].items()}
        cvs.append(cv)
    m = bm.m
    net_of = {f"{fp.ref}.{p.number}": p.net for fp in b.footprints for p in fp.pads}
    dcp.open_rails = {}
    dcp.joined = []           # groups of copper pieces joined only inside their source part (joined_pieces)
    for _ in range(OPEN_PASSES):
        raw, bad = [], []
        for cv in cvs:
            lost = []
            raw.append(DC.injections(dcp, cv, lost))
            bad += [x for x in DC.imbalance(dcp, raw[-1], lost) if x not in bad]
        if bad:
            # a plan whose current does not balance is no power flow: the solve would call it open copper (or absorb a
            # small error as a cut-off pad). Said as what it is, and the band is not computed
            notes.append(f"{DC_UNBALANCED}: {'; '.join(bad[:4])}{'; ...' if len(bad) > 4 else ''}: the DC band is not "
                         f"computed")
            return []
        out_ = sorted({p for inj in raw for p in inj if p not in m.terminals})
        if out_ and not dcp.open_rails:
            notes.append(f"DC: pads outside the copper model ({', '.join(out_[:6])}): their currents are left out")
        injs = [rejoin(inj, dcp.joined) for inj in ({p: a for p, a in inj.items() if p in m.terminals} for inj in raw)]
        if not any(injs):
            notes.append("DC: no rail with a source and a load" + (" left (every rail is open)" if dcp.open_rails else "")
                         + "; the DC band is empty")
            return []
        t_band = time.time()
        res = ES.potentials_many(m, injs, 0.0, net=net_dc, op=op_dc, light=True,
                                 system=_dc_system(system, op_dc) if isinstance(system, dict) else system)
        log("solver: " + _solver_line(_solver_row(0.0, res, time.time() - t_band, band="dc")))
        info = next((i for V, i in res if V is None), None)
        if info is None:
            # balanced, but a load may take its current through parts off its rail (a rail piece cut off its source
            # and tied to ground only through a divider or a pull-down): its constant current then drives the piece
            # past its source's polarity (dj-bauer dac-pcb: 0.1 A through 12.1 kOhm, -600 V, 33 W in 0603 resistors).
            # An unpowered load draws nothing: such loads are left out like an open rail's, and the board solved again
            dead = unpowered_loads(dcp, res)
            if not dead:
                break
            for ld in dead:
                dcp.open_rails.setdefault(ld["rail"], dict(note=UNPOWERED_NOTE, loads=[]))["loads"].append(
                    f"{ld['ref']}@{ld['rail']}")
            dcp.loads = [ld for ld in dcp.loads if not any(ld is x for x in dead)]
            notes.append(f"{DC_OPEN_RAILS} {', '.join(sorted({ld['rail'] for ld in dead}))}: {UNPOWERED_NOTE}: "
                         f"{', '.join(sorted({ld['ref'] + '@' + ld['rail'] for ld in dead}))} left out of the DC and heat "
                         f"bands; the other rails are computed")
            continue
        # a source whose pads on one net lie in separate pieces of copper (a connector's or module's pins joined only
        # inside it, off the board): each piece takes its own loads' current from its pads; solved again
        new = joined_pieces(dcp, info, net_of, injs)
        if new:
            dcp.joined += new
            for g in new:
                pads = [t for _, S in g for t in S]
                notes.append(f"DC: {'/'.join(sorted({net_of.get(t, '?') for t in pads}))} reaches the board in "
                             f"{len(g)} pieces of copper at the source pads {', '.join(pads[:6])}"
                             f"{', ...' if len(pads) > 6 else ''}, joined only inside "
                             f"{', '.join(sorted({t.rsplit('.', 1)[0] for t in pads}))} (off the board): each piece "
                             f"takes its own loads' current from its pads")
            continue
        # copper open on some rails (an unrouted connection, a fill island): the loads whose current has no way
        # through it are left out and the rest of the board is solved again; one open rail no longer voids the DC
        # and heat bands of every other rail (the total stays incomplete: the open rail's harms are missing)
        drop, rails = open_loads(dcp, info, net_of)
        if not drop:
            notes.append(f"DC: copper open: {open_note(info, net_of)} (unrouted, or a path "
                         f"only through a part that is open at DC): the DC band is not computed")
            return []
        for r in rails:
            dcp.open_rails.setdefault(r, dict(note=open_note(info, net_of), loads=[]))
        for ld in drop:
            dcp.open_rails.setdefault(ld["rail"], dict(note=open_note(info, net_of), loads=[]))["loads"].append(
                f"{ld['ref']}@{ld['rail']}")
        dcp.loads = [ld for ld in dcp.loads if not any(ld is x for x in drop)]
        notes.append(f"{DC_OPEN_RAILS} {', '.join(rails)}: {open_note(info, net_of)} (unrouted, or a path only through a "
                     f"part that is open at DC): {', '.join(sorted({ld['ref'] + '@' + ld['rail'] for ld in drop}))} "
                     f"left out of the DC and heat bands; the other rails are computed")
    else:
        notes.append(f"DC: copper open after {OPEN_PASSES} passes: the DC band is not computed")
        return []
    # Rail labels alone omit active terminals such as the low-side switch
    # and a floating load's return. Use the solved injections at every corner.
    dc_nets = set(dcp.feeds) | set(dcp.grounds)
    dc_nets.update(net_of[t] for inj in injs for t, amps in inj.items() if amps and net_of.get(t))
    trk = DC.track_currents(bm, b.tracks, net_dc, nets=dc_nets)
    loss, drops, heat = [], {}, []
    for c, (V, info) in enumerate(res):
        ob = DC.observe(dcp, cvs[c], V, info, tracks=trk)
        if ac_copper is not None:
            u_, P_, bud = ob["loss"]
            P_ += float(ac_copper[c])
            ob["loss"] = (P_ / bud if bud > 0 else 0.0, P_, bud)
        loss.append(ob["loss"])
        if c == 0:                     # the typical point's DC copper loss by net (the switching harmonics' apart)
            try:
                by_net = {k: round(v, 12) for k, v in DC.copper_loss_by_net(bm, info).items()}
            except Exception as e:  # noqa: BLE001 (a breakdown the mesh cannot give is said, the loss itself stands)
                by_net = None
                notes.append(f"DC: copper loss by net not available ({type(e).__name__}: {e})")
            dc_typ = ob["loss"][1] - (float(ac_copper[c]) if ac_copper is not None else 0.0)
        for (ref, rail, u, dv, bnd), (_, _, sdv) in zip(ob["drops"], ob["drops_signed"]):
            drops.setdefault((ref, rail), [None] * ncp)[c] = (u, dv, bnd, sdv)
        heat.append(max(ob["heat"], key=lambda h: h[1]) if ob["heat"] else None)
    rows = []
    us = [x[0] for x in loss]
    rows.append(dict(observer="dc:copper_loss", source="dc", kind="dc_loss", u=us[0], u_lo=min(us), u_hi=max(us),
                     P_mW=round(loss[0][1] * 1e3, 3), budget_mW=round(loss[0][2] * 1e3, 3),
                     _tcr=dict(us=list(us), vals=[x[1] for x in loss], nets=None, key="P_mW", scale=1e3),
                     basis=f"copper dissipation{' (DC and switching harmonics)' if ac_copper is not None else ''} "
                           f"against {dcp.loss_share:.0%} of the delivered power"))
    for c in range(ncp):
        tot[c] += HA.phi(us[c])
    obs = [] if obs_out is None else obs_out
    obs.append(dict(id="loss.copper", unit="W", values=[x[1] for x in loss], u=us,
                    scope=dict(kind="dc_loss", nets=sorted(dc_nets),
                               # W at the typical point: DC dissipation by the net of the copper it is in; the rest
                               # of the DC loss (via barrels, bridges, well links) and the switching harmonics apart
                               by_net=by_net, dc_other_W=None if by_net is None else dc_typ - sum(by_net.values()),
                               ac_W=float(ac_copper[0]) if ac_copper is not None else 0.0),
                    reference=dict(value=loss[0][2], basis=f"{dcp.loss_share:.0%} of the delivered power"),
                    label="copper dissipation" + (" (DC and switching harmonics)" if ac_copper is not None else " (DC)")))
    QT.check(obs[-1])
    rows[0]["_tcr"]["obs"] = obs[-1]
    floating_returns = {(ld["ref"],ld["rail"]):ld["negative_net"] for ld in dcp.loads if ld.get("negative_net")}
    for (ref, rail), vals in drops.items():
        ret = floating_returns.get((ref,rail))
        pair = [rail,ret] if ret else [rail]
        span = "differential output voltage" if ret else "rail's voltage"
        u_ = [v[0] if v else 0.0 for v in vals]
        for c in range(ncp):
            tot[c] += HA.phi(u_[c])
        v0 = vals[0] or (0.0, 0.0, 0.0, 0.0)
        # values >= 0, a Clamp (haslam.excite.quantity): max(sigma dv, 0) at haslam.excite.dc.observe (sigma the rail's sign),
        # not |dv|; signed: rail plus ground difference as solved, of the other sign where the load's ground sits below
        # its source's (another rail's return current in shared ground copper)
        obs.append(dict(id="drop.rail", unit="V", values=[v[1] if v else 0.0 for v in vals], u=u_,
                        signed=[v[3] if v else 0.0 for v in vals],
                        scope=dict(kind="dc_drop", load=ref, rail=rail, parts=[ref], nets=pair),
                        reference=dict(value=v0[2], basis=f"{dcp.drop_share:.0%} of the {span}"),
                        label=f"DC drop from {' / '.join(pair)}'s source to {ref}"))
        QT.check(obs[-1])
        rows.append(dict(observer=f"dc:drop:{ref}@{rail}", source="dc", kind="dc_drop", u=u_[0], u_lo=min(u_), u_hi=max(u_),
                         dV_mV=round(v0[1] * 1e3, 3), budget_mV=round(v0[2] * 1e3, 2),
                         _tcr=dict(us=list(u_), vals=[v[1] if v else 0.0 for v in vals], nets=pair if ret else [rail] + sorted(dcp.grounds),
                                   key="dV_mV", scale=1e3, obs=obs[-1]),
                         basis=f"{'differential' if ret else 'rail + ground'} drop from the source "
                               f"against {dcp.drop_share:.0%} of the {span}"))
    if any(heat):
        u_ = [h[1] if h else 0.0 for h in heat]
        for c in range(ncp):
            tot[c] += HA.phi(u_[c])
        worst = max((h for h in heat if h), key=lambda h: h[1])
        tr = trk.tracks[worst[0]]
        h0 = heat[0]
        obs.append(dict(id="heat.track", unit="K", values=[h[2] if h else 0.0 for h in heat], u=u_,
                        scope=dict(kind="dc_heat", nets=[tr.net], layer=tr.layer, width_mm=tr.width),
                        reference=dict(value=dcp.dT_max, basis="IPC-2221 rise"),
                        label=f"temperature rise of the hottest track (worst corner: {tr.net} on {tr.layer}, "
                              f"{tr.width} mm)"))
        QT.check(obs[-1])
        rows.append(dict(observer=f"dc:heating:{tr.net}@{tr.layer}", source="dc", kind="dc_heat", u=u_[0], u_lo=min(u_),
                         u_hi=max(u_), dT_K=round(h0[2], 2) if h0 else None, I_A=round(abs(worst[3]), 3),
                         track=dict(net=tr.net, layer=tr.layer, width=tr.width, start=tr.start, end=tr.end),
                         basis=f"hottest track by IPC-2221 against {dcp.dT_max:g} K"))
    log(f"DC band: {len(dcp.loads)} loads on {len(dcp.feeds)} rails, {len(cvs)} corners in {time.time() - t0:.1f}s")
    notes.extend(f"DC: {n}" for n in dcp.notes)
    return rows


THIN_SHARE = 0.25         # a priced net with this share of its copper in features under 3 cells is reported


def _board_R_rows(bd, bm, net, op, s, f0, key, nsub):
    """A cell's R_loop at f_sw, 3 f_sw, 5 f_sw from the board solve's network with each layer's R corrected for skin
    (haslam.em.skin, as the window's): (rows, None), or (None, reason) if a solve failed. The fallback
    where the cell has no refined window (--no-cells, a window over its budget or open)."""
    from haslam.em import solve as ES
    from .hotloop import HARMONICS, _skin_R
    out = []
    R0 = net.R
    for n in HARMONICS:
        f = n * f0
        sol = bd.circuit.solve(f, [s])[s.name]
        inj = {p: j for p, j in sol[key].items() if p in bm.m.terminals and abs(j) > 1e-12}
        net.R = _skin_R(net, f, nsub)
        try:
            (_, info), = ES.potentials_many(bm.m, [inj], f, net=net, op=op, light=True, leak=CELL_LEAK)
        finally:
            net.R = R0
        if info["unbalanced"]:
            return None, "open copper"
        if not info.get("converged", True):
            return None, f"copper solve did not converge at {f:g} Hz"
        # the copper's own dissipation of the cell's current (haslam.excite.ripple.p1, skin-corrected R): never negative
        from . import ripple as RP
        out.append(dict(n=n, f_MHz=round(f / 1e6, 4), R_mohm=round(2 * RP.p1(net, info["I"], f, nsub) * 1e3, 4)))
    return out, None


def _ripple_observations(bd, brief, bm, net, op, srcs, obs, bands, cps, ncp, uncomputed, notes, key, nsub, log):
    """loss.copper_ac per switching cell (haslam.excite.ripple): its inductor's ripple current through the board's copper,
    solved on the board solve's network at f_sw, 3 f_sw, 5 f_sw (one batch per frequency for all cells). A cell
    whose ripple path is open adds "ripple:<cell>" to `uncomputed`; one without an inductor gets a note."""
    from haslam.em import solve as ES
    from . import ripple as RP
    t0 = time.time()
    todo = []
    for s in srcs:
        if s.kind != "cell" or s.name in uncomputed:
            continue
        o = next((x for x in obs if x.kind == "overshoot" and x.meta.get("source") == s.name), None)
        e, ref = RP.inductor_elem(bd, brief, s)
        if e is None or o is None:
            notes.append(f"{s.name}: no inductor{' ' + ref if ref else ''} in the circuit: its ripple's copper loss "
                         f"(loss.copper_ac) is not modelled")
            continue
        f0 = bands[s.name]["fund"]
        L = (e.z(2 * math.pi * f0)).imag / (2 * math.pi * f0)
        rs = bd.circuit.src(f"ripple:{s.meta.get('cell')}", bd.net_of[e.pa], bd.net_of[e.pb], pa=e.pa, pb=e.pb,
                            kind="ripple")
        bd.circuit.sources.remove(rs)
        todo.append(dict(s=s, o=o, rs=rs, L=L, f0=f0, P=[]))
    for n in RP.HARMONICS:
        live = [t for t in todo if t["P"] is not None]
        if not live:
            break
        injs = []
        for t in live:
            Ja = bd.circuit.solve(n * t["f0"], [t["rs"]])[t["rs"].name][key]
            injs.append({p: j for p, j in Ja.items() if p in bm.m.terminals and abs(j) > 1e-12})
        # one frequency per cell set: cells of one board share f_sw only when their intents do; solve per frequency
        for f in sorted({n * t["f0"] for t in live}):
            grp = [(t, i) for t, i in zip(live, injs) if n * t["f0"] == f]
            # a load island the ripple reaches with under 1 % of it (an unrouted MCU on the output rail) changes its
            # loss by under 2 %: taken up, not called open
            res = ES.potentials_many(bm.m, [i for _, i in grp], f, net=net, op=op, light=True, leak=RP.LEAK)
            for (t, _), (_, info) in zip(grp, res):
                if info["unbalanced"] or not info.get("converged", True):
                    why = (f"path is open ({open_note(info, bd.net_of)})" if info["unbalanced"]
                           else f"solve did not converge at {f:g} Hz")
                    notes.append(f"{t['s'].name}: the inductor ripple's {why}; loss.copper_ac is not computed")
                    uncomputed.append(t["rs"].name)
                    t["P"] = None
                    continue
                t["P"].append(RP.p1(net, info["I"], f, nsub))
                info.pop("x", None), info.pop("I", None)
    out = []
    for t in todo:
        if t["P"] is None:
            continue
        s, Pf = t["s"], RP.p1_of_f([n * t["f0"] for n in RP.HARMONICS], t["P"])
        vals = []
        for c in range(ncp):
            val = {k[1]: v for k, v in cps[s.name][c].items()}
            dI = RP.ripple_amplitude(val, t["L"])
            vals.append(RP.loss(dI, val.get("D", 0.5), val.get("f_sw_Hz", 0.0), Pf) if val.get("f_sw_Hz") else 0.0)
        ob = O.observation(bd, t["o"], s, vals, [0.0] * ncp)
        val0 = {k[1]: v for k, v in cps[s.name][0].items()}
        ob.update(id="loss.copper_ac", unit="W", reference=dict(value=None, basis="none: a loss is priced, not bounded"),
                  label=f"inductor ripple copper loss of {s.name}: dI {RP.ripple_amplitude(val0, t['L']):.3g} A p-p "
                        f"(L {t['L'] * 1e6:.3g} uH) through the board's copper, R_eff "
                        f"{2 * t['P'][0] * 1e3:.3g} mOhm at f_sw (skin)")
        ob["scope"]["kind"] = "copper_ac_loss"
        ob["scope"]["R_eff_ohm"] = [2 * x for x in t["P"]]
        ob["scope"]["L_H"] = t["L"]
        out.append(QT.check(ob))
    if todo:
        log(f"ripple: {len(out)} cells' inductor ripple through the copper in {time.time() - t0:.1f}s")
    return out


# the observations scope "losses" reports: every loss term (the cells' loop, AC loop and switch-node losses, the DC
# band's copper loss, the heat band's part losses) and what the same bands give at no extra solve (overshoot from the
# cells' own solve, rail drop, track heating, junction temperatures). Dropped: the noise and EMI observers
# (supply.peak, pickup.peak, cable_cm.v) and every non-cell source's solves. No board-level AC copper loss outside
# the cells exists in this evaluator (haslam.excite.wideband has it), so none is kept or dropped.
SCOPE_KINDS = ("overshoot.peak", "loss.loop", "loss.loop_ac", "loss.swnode", "loss.copper", "loss.copper_ac",
               "loss.part", "drop.rail", "heat.track", "temp.junction", "temp.rise")


def load_drc(path, drc=None):
    """(report dict or None, its source) of a KiCad DRC report (kicad-cli pcb drc --format json): `drc` a path or a
    dict; None looks for the scorer's drc.json beside the board (or in score/ there); False: none."""
    import os
    if drc is False:
        return None, None
    if isinstance(drc, dict):
        return drc, "given"
    cands = [drc] if drc else ([os.path.join(os.path.dirname(os.path.abspath(path)), n)
                                for n in ("drc.json", os.path.join("score", "drc.json"))] if path else [])
    for c in cands:
        if c and os.path.isfile(c):
            with open(c) as f:
                return json.load(f), os.path.basename(c) if not drc else c
    if drc:
        raise FileNotFoundError(f"DRC report {drc} not found")
    return None, None


def drc_open_cells(rep, brief, srcs):
    """{cell source: the DRC item} for each cell one of whose loop pads (its brief structure's `loop`, and its
    switch pins) the report lists among the unconnected items ("Pad N [NET] of REF ...")."""
    import re
    if not rep:
        return {}
    pads = set()
    for u in rep.get("unconnected_items") or []:
        for it in u.get("items") or []:
            m = re.match(r"Pad (\S+) \[[^\]]*\] of (\S+)", it.get("description") or "")
            if m:
                pads.add((f"{m.group(2)}.{m.group(1)}", it.get("description")))
    if not pads:
        return {}
    ref = {u: p["ref"] for u, p in brief["parts"].items()}
    out = {}
    for s in srcs:
        if s.kind != "cell":
            continue
        st = next((x for x in brief.get("structures") or [] if x.get("id") == s.meta.get("cell")), {})
        mine = {t for t in (s.pa, s.pb) if t}
        for u, pin in st.get("loop") or []:
            for n in (pin if isinstance(pin, list) else [pin]):
                if ref.get(u):
                    mine.add(f"{ref[u]}.{n}")
        hit = sorted(d for t, d in pads if t in mine)
        if hit:
            out[s.name] = "; ".join(hit[:3])
    return out


CELL_LEAK = 0.01             # share of a cell's current an island may hold before its loop counts as open

# a working converter's hot-loop and AC copper losses stay far below its throughput; above this share they are flagged
LOOP_LOSS_FRAC = 0.1


def loss_cap(val):
    """The most a working cell's layout may lose at one corner (val: {param: value}): LOOP_LOSS_FRAC of its throughput
    |V| I. A dissipation: a negative bus (-12 V) caps at its magnitude; a signed cap read negative and the `cap > 0`
    guard then switched the check off on that bus."""
    return LOOP_LOSS_FRAC * QT.Magnitude.bound(val.get("V_V", 0.0)) * val.get("I_A", 0.0)

# a loop whose copper resistance at f_sw exceeds this share of the load's V / I is open: it closes through a part, not
# copper (largest working loop seen: 0.031; kestrel's 20 kHz half bridges, working, 0.11-0.16). Between, a loss above
# LOOP_LOSS_FRAC of V I is flagged implausible instead
OPEN_R_FRAC = 1.0

# what an open cell is priced in, each at its cap (haslam.intent counts them; its other harms stay not computed)
OPEN_KINDS = ("overshoot.peak", "loss.loop", "loss.loop_ac")


def cap_implausible_losses(observations, cps, notes):
    """A closed cell's layout losses above LOOP_LOSS_FRAC of its throughput |V| I are no working converter's: the
    inputs are wrong (the cell's I, V or circuit), not the copper. Flagged implausible and capped there (haslam.intent
    prices the cap, the same for every layout, and lists them), never reported as a layout's loss. The throughput
    is a magnitude: a -12 V cell's signed cap was negative, so its losses were never checked."""
    for ob in observations:
        if ob["id"] not in ("loss.loop", "loss.loop_ac", "loss.copper_ac") or ob.get("open"):
            continue
        name = ob["scope"].get("source")
        if name not in cps:
            continue
        caps = []
        for c in range(len(ob["values"])):
            val = {k[1]: v for k, v in cps[name][c].items()}
            caps.append(loss_cap(val))
        over = [v > cp for v, cp in zip(ob["values"], caps) if cp > 0]
        if any(over):
            w = max(range(len(caps)), key=lambda c: ob["values"][c] / caps[c] if caps[c] > 0 else 0.0)
            ob["implausible"] = (f"{ob['values'][w]:.3g} W exceeds {LOOP_LOSS_FRAC:.0%} of the cell's throughput "
                                 f"|V| I = {caps[w] / LOOP_LOSS_FRAC:.3g} W: beyond any working converter (are the "
                                 f"cell's I, V and switches right?)")
            ob["cap_values"] = caps
            notes.append(f"{name}: {ob['id']} implausible, capped: {ob['implausible']}")


def open_cell_observations(bd, o, s, vals, where):
    """An open hot loop's observations at their caps, per corner (vals[c]: {param: value}): the commutated
    current has no path but the switch itself, so the switch node rings until the switch's absolute maximum
    (overshoot V_abs - V, u = 1: no excess to price, and the total is not computed for an open cell), and each of the loop's two losses is the
    cell's whole throughput V I (a converter whose hot loop is open converts nothing; a closed loop's layout
    loss is far below it: 1/2 L I^2 f_sw = V I needs L = 2 V / (I f_sw), microhenries). Each layout with the cell
    open prices alike, at most what any closed loop could; haslam.intent prices them and lists them as open."""
    why = f"hot loop open: {where}"
    # the bus's magnitude: a -12 V cell's throughput is 12 V x I (a dissipation, never negative)
    V = [QT.Magnitude.bound(v.get("V_V", s.meta.get("V", 0.0))) for v in vals]
    ov = [max(HA.v_abs_at(dict(v, V_V=Vc)) - Vc, 1e-3) for Vc, v in zip(V, vals)]
    us = [1.0] * len(vals)
    out = [O.observation(bd, o, s, ov, us)]
    out[0]["u_scale"] = "rating"
    out[0]["label"] = f"{o.name} <- {s.name}: OPEN, at the switch's absolute maximum"
    # the throughput |V| I: a negative bus (-12 V) converts as much power as a positive one (the signed bus
    # priced an open -12 V cell's losses negative, below any closed layout's)
    P_ = [abs(Vc) * v.get("I_A", 0.0) for Vc, v in zip(V, vals)]
    for id_, kind in (("loss.loop", "loop_loss"), ("loss.loop_ac", "loop_ac_loss")):
        ob = O.observation(bd, o, s, list(P_), [0.0] * len(vals))
        ob.update(id=id_, unit="W", reference=dict(value=None, basis="none: a loss is priced, not bounded"),
                  label=f"{'hot-loop loss' if id_ == 'loss.loop' else 'hot-loop AC conduction loss'} of {s.name}: "
                        f"OPEN, at the cell's throughput V I")
        ob["scope"]["kind"] = kind
        out.append(ob)
    for ob in out:
        ob["open"] = why
        ob["capped_at"] = max(ob["values"], default=0.0)
        QT.check(ob)
    return out


def mesh_report(m, priced, nsub):
    """(report dict, notes) on how well the raster resolves the board: Mesh.check's per-layer warnings, the priced
    nets (the aggressors' and observers' patterns) whose copper is mostly narrower than 3 cells, and the known
    discretization biases at this pitch and nsub (physics-driven-build.md, 'Checks of the field solver')."""
    warn = m.check()
    res = m.resolution(priced)
    thin = {n: round(t / a, 3) for n, (t, a) in sorted(res.items()) if a and t / a >= THIN_SHARE}
    rep = dict(pitch_mm=m.pitch, nsub=nsub, layer_warnings=warn, priced_nets_under_3_cells=thin,
               inductance_bias=MESH_BIAS, skin_effect=SKIN_NOTE)
    notes = [f"mesh: {w}" for w in warn]
    if thin:
        notes.append(f"mesh: priced nets with copper under 3 cells ({3 * m.pitch:g} mm) across: "
                     + ", ".join(f"{n} {f:.0%}" for n, f in list(thin.items())[:8])
                     + "; their R and near-field inductance are those of the tracks as drawn, their return current resolved to one cell")
    notes.append(f"mesh: {MESH_BIAS}")
    return rep, notes


FIELD_KINDS = ("overshoot", "supply", "victim", "cm", "radiated")   # harms that rest on the copper's inductance
# loop inductance at 0.25 mm pitch against the finest solve (tools/research/physics/em_skin_nsub_check.py --pitch;
# docs/research/physics/field-solver-accuracy.md): hot loops and plane pairs +5..+11% over the 0.0625 mm solve (+16%
# over its extrapolation; the boost hot loop +15%), small decap loops -4..+1%, at any angle and offset of a track to the
# grid (tests/test_em_invariance.py); scaled with the pitch
L_BIAS_HI = 0.16
L_BIAS_LO = 0.05


def bias_hazards(harms, pitch):
    """Hazards for field harms whose margin to their bound is inside the raster's inductance error at this pitch:
    a pass by less than L_BIAS_LO (scaled) may be a fail on a finer mesh (warn); a fail by less than L_BIAS_HI may be
    a pass (info)."""
    hi, lo = L_BIAS_HI * pitch / 0.25, L_BIAS_LO * pitch / 0.25
    out = []
    for h in harms:
        u = h.get("u_hi") or 0.0
        if h.get("kind") not in FIELD_KINDS or not (1.0 - lo < u <= 1.0 + hi):
            continue
        near_pass = u <= 1.0
        out.append(dict(
            code="field_harm_within_mesh_error", severity="warn" if near_pass else "info",
            category="electrical" if near_pass else "data",
            message=(f"{h['observer']} from {h['source']} passes its bound by less than the field solver's possible "
                     f"inductance underestimate at {pitch:g} mm pitch, so it may fail." if near_pass else
                     f"{h['observer']} from {h['source']} exceeds its bound by less than the field solver's inductance "
                     f"excess at {pitch:g} mm pitch, so it may pass on a finer mesh."),
            objects=[h["observer"], h["source"]],
            evidence=dict(u_hi=round(u, 4), error_band=[-round(lo, 3), round(hi, 3)], pitch_mm=pitch,
                          source="docs/research/physics/field-solver-accuracy.md (mesh bias)"),
            fix=("Re-evaluate at --pitch 0.125 (about 4x the cells), or add margin: shorten or tighten this loop."
                 if near_pass else "Re-evaluate at --pitch 0.125 (about 4x the cells) before changing the layout for this harm.")))
    return out


MESH_BIAS = ("loop inductances at the 0.25 mm pitch differ from converged values by -4% to +16% (hot loops and plane pairs "
             "read high, first order in pitch; small decap loops of thin tracks a few percent low); "
             "comparisons of two layouts at one pitch cancel most of it (docs/research/physics/field-solver-accuracy.md)")
SKIN_NOTE = ("copper crowding through the thickness from nsub filaments (haslam.em.mesh.Layer): at nsub = 2, R is within 5% "
             "to 10 MHz but 0.56x at 100 MHz, while L (which sets this evaluator's harms) is within 0.2% at 10 MHz and 1.6-3.6% "
             "high at 100 MHz; the wideband evaluator corrects R (haslam.em.skin)")


def apply_tcr(rows, tcr, tot, notes, hazards):
    """The DC band's copper loss and rail drops at the copper's own temperature (haslam.excite.heat.tcr_solve): each
    corner's value and u times the heat band's copper-loss factor at that corner (a drop: the largest factor of its
    rail and the grounds; a net without sustained heat: the ambient's 1 + alpha (T_amb - 20 C); never below 1). The DC band ran at
    the corners' peak currents, the heat band at their sustained draw: copper temperature follows the sustained
    heat (seconds), so a peak flows through copper at that temperature. Per-corner totals take the change. A
    corner without a steady state (thermal runaway) adds a block hazard. Removes the rows' working '_tcr' keys."""
    fac = tcr.get("factor") if tcr and not tcr.get("incomplete") else None
    for r in rows:
        t = r.pop("_tcr", None)
        if not t or not fac:
            continue
        us, vals = t["us"], t["vals"]
        new_u, new_v, fs = [], [], []
        for c in range(len(us)):
            if c < len(fac):
                if t["nets"]:
                    nf = tcr["net_factor"][c]
                    f = max([nf[n] for n in t["nets"] if n in nf] or [tcr["a0"][c]])
                else:
                    f = fac[c]
            else:
                f = 1.0
            # never below the 20 C value: the corners pair the DC band's peak currents with the heat band's ambient at
            # random, and a cold ambient must not lower the sampled worst drop (a cold board's copper is the better case)
            f = max(f, 1.0)
            fs.append(f)
            nu = us[c] * f
            tot[c] += HA.phi(nu) - HA.phi(us[c])
            new_u.append(nu)
            new_v.append(vals[c] * f)
        r.update(u=new_u[0], u_lo=min(new_u), u_hi=max(new_u), copper_temp_factor=round(new_v[0] / vals[0], 4) if vals[0] else None)
        r[t["key"]] = round(new_v[0] * t["scale"], 3)
        ob = t.get("obs")
        if ob is not None:
            ob["values"], ob["u"] = new_v, new_u
            if "signed" in ob:
                ob["signed"] = [v * f for v, f in zip(ob["signed"], fs)]
            ob["label"] += " (copper at its temperature)"
            QT.check(ob)
    for rw in (tcr or {}).get("runaway", []):
        if not rw["runaway"]:
            continue
        hazards.append(dict(
            code="thermal_runaway_copper", severity="block", category="thermal",
            message=f"Copper on {', '.join(rw['nets'][:3])} has no steady temperature at corner {rw['corner']}: its resistance "
                    f"rises with temperature faster than the board sheds the heat, so it heats until it fuses.",
            objects=list(rw["nets"]),
            evidence=dict(loop_gain=rw["gain"], gain_limit=1.0, T_reached_C=rw["T_max_C"], T_amb_C=rw["T_amb_C"],
                          copper_W_at_20C=rw["copper_W_at_20C"], corner=rw["corner"],
                          source="haslam.excite.heat.tcr_solve; docs/topics/physics/thermal-physics.md 'TCR feedback'"),
            fix="Widen the named nets' copper (or pour it, or add parallel layers and vias) so its resistance and heat fall, "
                "or lower the current through it."))
        break


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.excite.evaluate")
    ap.add_argument("board")
    ap.add_argument("--components", help="Measured controller facts bound to the board's component identities")
    ap.add_argument("--pitch", type=float, default=0.25)
    ap.add_argument("--nsub", type=int, default=2, help="filaments through each copper layer's thickness (haslam.em.mesh.Layer)")
    ap.add_argument("--window", type=float, nargs=4)
    ap.add_argument("-o")
    ap.add_argument("--no-lumped", action="store_true", help="copper only, with the circuit's ideal-copper split")
    ap.add_argument("--intent", help="operating facts (JSON: operating conditions, part facts, requirements), or a "
                    "haslam.intent/1 document that carries them")
    ap.add_argument("--project", help="the board's project (.kicad_pro / .kicad_dru, or a folder holding them) when they are "
                    "not beside it: its design rules decide the zone fills (default: beside the board, else the task "
                    "folder's in/board.kicad_pro, else KiCad's defaults, said in a note)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--cell-pitch", type=float, default=None,
                    help="pitch (mm) of each switching cell's window solve (default haslam.excite.hotloop.CELL_PITCH)")
    ap.add_argument("--no-cells", action="store_true", help="skip the cells' window solves")
    ap.add_argument("--drc", help="KiCad DRC report (JSON) of this board: a cell with a loop member it lists as "
                    "unconnected is open (default: drc.json or score/drc.json beside the board, if present)")
    ap.add_argument("--no-drc", action="store_true", help="ignore any DRC report")
    ap.add_argument("--scope", choices=["losses"], help="losses: only the loss terms (cells' loop, AC loop and "
                    "switch-node losses with their primaries; DC copper loss, part losses) and what their bands give "
                    "free (overshoot, drop, heat); no noise or EMI observers. Same values as the full evaluation")
    ap.add_argument("--no-cell-skin", action="store_true", help="the window solves without the skin correction")
    ap.add_argument("--max-cells", type=float, default=None,
                    help="raster budget (cells x copper layers): the pitch doubles until the board's window fits it")
    ap.add_argument("--add-part", action="append", default=[], metavar="KIND:PAD_A:PAD_B:VALUE",
                    help="a hypothetical part between two pads, no copper of its own (C:U101.9:U101.17:2.2n): the exact "
                         "check of a haslam.intent advice")
    ap.add_argument("--remove-part", action="append", default=[], metavar="REF",
                    help="take a part out of the circuit, its pads and copper kept: the exact check of a node.remove_c advice")
    ap.add_argument("--edit", action="append", default=[], metavar="SPEC",
                    help="a circuit edit (add:C:PA:PB:1n, remove:REF, series:REF:249k, value:REF:8.2p, move:REF:PA:PB): "
                         "the exact check of a haslam.intent.advise entry (apply_edit)")
    ap.add_argument("--sources", nargs="+", help="solve only these aggressors (a targeted re-solve: no DC, heat, "
                    "switch-node capacitance)")
    ap.add_argument("--transfer-probe", help="victim for per-net signed work with --sources, omits ripple, loop losses and cell windows")
    a = ap.parse_args(argv)
    from .beliefs import load_intent
    facts = load_intent(a.intent) if a.intent else None     # None: the board's own intent file (board_facts)
    if facts and facts.get("schema") == "haslam.intent/1":
        # the commander's intent (haslam.intent status scores against it): its operating facts, if it carries them.
        # One without them evaluated the board on class priors alone (no rails, sources, loads or pin facts), and
        # the DC band then came out open on boards whose facts close it.
        if not facts.get("facts"):
            ap.error(f"{a.intent} is a haslam.intent/1 document without operating facts; --intent takes the operating "
                     f"facts (<board>.operating.json beside it)")
        facts = facts["facts"]
    controllers = None
    if a.components:
        from haslam.stage import evidence
        from haslam.board.kicad_file import load as load_board
        with open(a.components, encoding="utf8") as f:
            controllers = evidence.bind(load_board(a.board), json.load(f))
        if not controllers:
            ap.error("empty controller evidence")
    r = evaluate(a.board, a.pitch, tuple(a.window) if a.window else None, nsub=a.nsub, log=lambda m: print(m, file=sys.stderr),
                 controller_evidence=controllers, transfer_probe=a.transfer_probe,
                 lumped=not a.no_lumped, intent=facts, seed=a.seed,
                 max_cells=int(a.max_cells) if a.max_cells else None, cells=not a.no_cells, cell_pitch=a.cell_pitch,
                 cell_skin=not a.no_cell_skin, drc=False if a.no_drc else a.drc, scope=a.scope,
                 add_parts=a.add_part, remove_parts=a.remove_part, edits=a.edit, sources=a.sources, project=a.project)
    if controllers:
        r["component_evidence"] = evidence.receipt(r, controllers)
    print_total(r["total"])
    print("assumptions:")
    for p in r["ledger"]:
        print(f"  {p['subject'][:28]:28s} {p['name']:9s} {p['typ']:10.4g} [{p['lo']:.4g} .. {p['hi']:.4g}] {p['unit']:2s} "
              f"{p['source']:10s} {p['basis'][:90]}")
    if r.get("cells"):
        from .hotloop import summary
        for line in summary(r["cells"]):
            print("cell:", line)
    for oc in r.get("open_cells") or []:
        print(f"OPEN hot loop: {oc['source']}: {oc['why']} (priced at its caps)")
    for rg in r["rings"]:
        print(f"ring: {rg['cell']}: copper loop {rg['L_copper_nH']} nH, f_ring {rg['f_ring_MHz']} MHz (C_sw hi/typ/lo)")
    print("harms (u at typical, [lowest .. highest over the corners]):")
    for h in r["harms"][:25]:
        extra = (f"edge share {h['edge_share']:.0%}" if h.get("edge_share") is not None else
                 f"worst harmonic {h.get('f_worst_MHz')} MHz" if h.get("f_worst_MHz") else
                 f"{h['P_mW']} of {h['budget_mW']} mW" if h["kind"] == "dc_loss" else
                 f"{h['dV_mV']} of {h['budget_mV']} mV" if h["kind"] == "dc_drop" else
                 f"{h['dT_K']} K at {h['I_A']} A" if h["kind"] == "dc_heat" else "")
        if h["kind"] == "heat":
            extra = f"T_j {h.get('T_C')} C (worst {h.get('T_hi_C')} C)"
        if h["kind"].startswith("dc_") or h["kind"] == "heat":
            print(f"  {h['u']:8.3f} [{h['u_lo']:7.3f} .. {h['u_hi']:7.3f}]  {extra:38s} {h['observer']}")
            continue
        print(f"  {h['u']:8.3f} [{h['u_lo']:7.3f} .. {h['u_hi']:7.3f}]  L {h['L_nH']:7.3f} nH  |Zf| {h['Zf_mohm']:7.2f} mOhm  "
              f"{extra:22s} {h['observer']}  <-  {h['source']}")
    if r["questions"]:
        print("would settle it (resting on class priors):")
        for q in r["questions"]:
            print(f"  {q['subject']} {q['name']}: {q['lo']:.4g}..{q['hi']:.4g} {q['unit']} ({q['basis'][:80]})")
    for n in r["notes"]:
        print("note:", n)
    from haslam.hazards import finalize, physics_hazards
    finalize(r, extra=physics_hazards({h["observer"]: dict(u=h["u"], kind=h["kind"], u_hi=h.get("u_hi"))
                                       for h in r.get("harms") or [] if h.get("u") is not None}))
    s = r["hazard_summary"]
    print(f"hazards: {s['block']} block, {s['warn']} warn, {s['info']} info")
    if a.o:
        json.dump(r, open(a.o, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
