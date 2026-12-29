# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Effective routing constraints: what KiCad's DRC will require of every track and via the
router may draw, per net, copper layer and partner, reduced to what Freerouting can hold.

Freerouting's model is a set of net classes (a track width per layer, a via padstack, a
clearance matrix between clearance classes per layer) plus obstacles. KiCad's is a rule
engine evaluated per pair of items. `plan(info, board_path)` maps one onto the other:

- **Routing classes.** Nets that KiCad treats alike (same effective netclass, diff-pair
  membership, same width and via limits, same answers to net-specific custom rules) share
  a class. Width per layer = the netclass width (KiCad's "opt") clamped into [min, max] of
  the track-width constraint on that layer; via = netclass size raised to the via-diameter,
  hole-size and annular-ring minimums, in whole micrometres.
- **Vias.** Freerouting holds separate clearances for a class's vias when the class rule
  has typed clearances (wire_via, via_via): KiCad's hole-to-hole and hole clearances, which
  bind only vias, go there, so vias are not over-constrained against tracks or tracks
  against vias.
- **Clearance matrix.** For every pair of classes and layer: track-track, track-via and
  via-via clearances, each KiCad's requirement (rules.strictest) with hole clearance taken
  through the via's annular ring and hole-to-hole through both drills.
- **Pin classes.** Every pad gets a clearance class: its copper clearance to each routing
  class on each layer, raised by hole clearance through its annular ring, by solder-mask
  aperture clearance on outer layers (expansion + mask-to-copper), and by how far its real
  copper on a layer extends beyond the shape the DSN carries (per-layer padstacks, custom
  pads with several outlines).
- **Obstacles.** NPTH holes, board cut-outs and stray Edge.Cuts/Margin shapes, copper
  graphics and texts, solder-mask openings drawn as graphics (on their outer copper layer,
  minus room round the netted pads they expose: _mask_openings), rule areas and
  thermal-spoke corridors become keepouts, each in an
  obstacle class carrying KiCad's requirement (rule areas and corridors: zero). A copper
  graphic that carries a net becomes a pin of that net instead (net_graphics), so the
  router connects its net to it and keeps the other nets away. So does the fill of every
  zone named "haslam-crit:..." (opts["crit_zones"], pours that haslam.route.critical emitted): a
  hard obstacle for other nets at the zone's clearance, while the zone stays a plane of
  its own net; other zones are planes only, which other nets may cross (KiCad's refill
  flows around them).

All lengths mm. Requirements are rounded up to 0.1 um (the DSN resolution); class widths and
via sizes stay inside the board's limits on KiCad's nm grid (quantize.fit).
"""
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union

from . import rules as R
from .quantize import UM, fit

RES = 1e-4          # mm: DSN resolution (0.1 um)
EPS_SHORT = 0.001   # mm: smallest clearance kept against foreign copper (overlap is a short)


def up(v, q=RES):
    """Round up to a multiple of q (with a little slack for float noise)."""
    return math.ceil(v / q - 1e-6) * q


# ----------------------------------------------------------------------------- items
def net_item(info, net, kind, layer=None, width=None):
    """A routed track or via of `net` as a rules item."""
    nc = info["nets"].get(net, {}).get("netclass", "Default")
    it = dict(type="Track" if kind == "track" else "Via", net=net, netclass=nc,
              constituents=nc.split(","), copper=True, connected=True, layer=layer)
    if kind == "track":
        it.update(width=width, layers=[layer] if layer else [])
    else:
        it.update(via_type="Through", drilled=True, plated=True, layers=list(info["copper"]))
    return it


def pad_item(info, pad):
    net = pad.get("net") or ""
    nc = info["nets"].get(net, {}).get("netclass", "Default") if net else "Default"
    return dict(type="Pad", net=net, netclass=nc, constituents=nc.split(","),
                copper=bool(pad.get("layers")), connected=True,
                pad_type={"pth": "Through-hole", "smd": "SMD", "conn": "Edge connector",
                          "npth": "NPTH, mechanical"}.get(pad.get("attr"), "SMD"),
                fab_property=pad.get("fab") or "None", ref=pad.get("ref"), lib=pad.get("lib"),
                drilled=bool(pad.get("drilled")), override=pad.get("override"),
                local=pad.get("local_clearance"), layers=pad.get("layers") or [])


def graphic_item(info, g):
    net = g.get("net") or ""
    connected = g.get("cls") == "PCB_SHAPE"
    nc = info["nets"].get(net, {}).get("netclass", "Default") if net else "Default"
    it = dict(type="Graphic" if connected else "Text", copper=True, connected=connected,
              layers=list(g.get("layers") or []), ref=None if not g.get("owner") else g["owner"])
    if connected:
        it.update(net=net, netclass=nc, constituents=nc.split(","))
    return it


EDGE_ITEM = dict(type="Graphic", copper=False, connected=False, layer="Edge.Cuts", layers=["Edge.Cuts"])


# ----------------------------------------------------------------------------- data
@dataclass
class RoutingClass:
    name: str
    nets: list
    netclass: str
    widths: dict            # layer -> mm
    via: tuple              # (diameter, drill) mm, the real via
    rep: str = ""           # representative net
    rep2: str = ""          # a second net of the class (for same-class pairs), or ""
    layers: list | None = None  # the layers its tracks may use, when a custom (constraint disallow track) rule
                                # keeps them off some (Freerouting's use_layer); None: every copper layer
    limits: dict = field(default_factory=dict)  # layer -> (min, max or None) track width of every member


@dataclass
class ObstacleClass:
    name: str
    values: dict            # (routing class name, layer) -> clearance mm


@dataclass
class Obstacle:
    kind: str               # 'keepout' | 'via_keepout' | 'wire_keepout' (tracks only; vias pass, as in KiCad)
    layer: str              # copper layer name or 'signal'
    geom: object            # shapely Polygon / MultiPolygon, or ('circle', x, y, d)
    cls: str                # obstacle class name
    why: str = ""
    outline: bool = False   # the region outside the board outline: for Freerouting, which treats the
                            # outline as a line it may route beside on either side; exact checks
                            # (critical_space.Space) test the outline itself


@dataclass
class Plan:
    copper: list
    classes: dict = field(default_factory=dict)        # name -> RoutingClass
    net_class: dict = field(default_factory=dict)      # net -> routing class name
    current_widths: dict = field(default_factory=dict)  # net -> {layer: (class width, width)} raised by width_current_margin
                                                        # or width_role_floor
    matrix: dict = field(default_factory=dict)         # (R, S, layer) -> mm (R <= S by name)
    pin_class: dict = field(default_factory=dict)      # (comp, pin) -> obstacle class name
    pin_exact: dict = field(default_factory=dict)      # (comp, pin) -> {(class, layer): (track, via) mm} measured
                                                       # from the pad's real copper (Space), where the DSN shape
                                                       # lies inside it
    obstacle_classes: dict = field(default_factory=dict)
    obstacles: list = field(default_factory=list)
    net_graphics: list = field(default_factory=list)   # (net, {layer: polygon}, obstacle class, why)
    stage_soft: list = field(default_factory=list)     # opt-in: soft stage copper prices (critical_grid.stage_soft_cost)
    edge_clearance: float = 0.0                        # for Freerouting's board outline
    neck_width: float | None = None
    class_floor: float = 0.0        # the narrowest routing-class width (bridge neck_floor "class")
    pad_shares: dict = field(default_factory=dict)     # net -> (floor mm, {"REF-NUM": share}): the pads that carry
                                                       # less than the net's current (pad_shares; the fork's list)
    need_assumed: list = field(default_factory=list)   # grounds whose need rests on a class-prior load current
    current_nets: dict = field(default_factory=dict)   # net -> mm: the nets with a planned current and the width
                                                       # it needs (current_nets; the fork's current_net_widths_um)
    min_width: float = 0.0                             # narrowest legal track for every net
    notes: dict = field(default_factory=dict)
    rule_board: object = None
    bridging_openings: list = field(default_factory=list)  # (layer, polygon, why, nets): mask openings that
                                                           # shut a pad in or expose two nets (haslam.route.blocked)
    pad_entry: str = "centreline"                      # where the grid router ends tracks at pads (pad_entry_mode)
    arc_policy: str = "arcs"                           # "arcs" or "keep45" (arc_policy)
    pad_rules: dict = field(default_factory=dict)      # info pad index -> PadRule (every pad routing may end on)
    process: str = "reflow"                            # soldering process (power_copper.process_of)
    unheld_rules: list = field(default_factory=list)   # haslam.hazards entries: custom rules the plan does not hold
    hazards: list = field(default_factory=list)        # haslam.hazards entries the plan raises (land_enlarged_by_track)
    mask: object = field(default=None, repr=False)     # _MaskIndex: other nets' mask apertures (PadRule.mask)

    def pad_rule(self, idx):
        """The PadRule of info pad `idx`, or None (a pad no routing ends on)."""
        return self.pad_rules.get(idx)


# ----------------------------------------------------------------------------- helpers
# clearance checks a board's project may turn off (rule_severities key -> constraint type)
IGNORABLE = {"clearance": "clearance", "hole_clearance": "hole_clearance", "copper_edge_clearance": "edge_clearance"}
# custom rule types KiCad tests beside these and reports under their names
PHYSICAL = {"clearance": "physical_clearance", "hole_clearance": "physical_hole_clearance"}
# Our own limits apply only where the board's rules are silent, and each can be overridden without
# code: a HASLAM_<NAME> text variable in the KiCad project wins over the run's opts (<name>), which win
# over the default here.
DEFAULTS = dict(
    ripup_cost_big=200,            # Freerouting's start rip-up cost (scoring.start_ripup_costs; its default 100) on
                                   # boards with more than ripup_big_pads pads: each pass searches harder, so fewer
                                   # but better passes. fr-ripup-ab6 (31 boards over 1,000 pads, counted work): opens
                                   # per attempt x0.950 [0.903, 0.989], DRC errors unchanged; the gain sits on 3-4
                                   # near-clean boards (x0.991 [0.976, 1.007] where more than 5 stay open). 100: off
    ripup_big_pads=1000,           # pads (plan pins) above which ripup_cost_big applies
    ignored_clearance_floor=0.1,   # mm: gap kept for a clearance check the board turns off (or the
                                   # board's own minimum, if larger); KiCad then checks only shorts
    plane_strict_share="odd",      # with planes "cost": inner layers whose one-net fill (refilled input)
                                   # covers at least this share of the board carry no traces (Freerouting
                                   # power layers); human boards leave 30 of 33 such layers at >= 0.8 free of
                                   # signals. "odd": 0.8 on odd seeds, none on even ones, so restarts try both
                                   # and the DRC picks (z280 needs it: ~94 open -> 3; heypcb kestrel, whose
                                   # human routes 1.6 m on its planes, is hurt: 28 -> 53); a number: every
                                   # seed; 0: never (bridge.strict_share)
    ball_escapes=1,                # 1: dog-bones for the inner rings of ball grids, laid with the plane
                                   # escapes (escape.dog_bones; gecko5 101 -> 69 open, nekoink 99 -> 77); 0: none
    pad_entry_overlap=0.05,        # mm: a track may end outside a pad when its copper still overlaps the pad by
                                   # this much (KiCad connects any overlap); a 0.4 mm-pitch WLP ball is left
                                   # cleanly no other way at 0.2 / 0.2 mm (critical_grid._escapes)
    pad_entry="centreline",        # where haslam's grid router ends a track at a pad: "centreline" (rule D: the
                                   # plan's per-pad rule, pad_entry.centreline_targets: on the land's long centre
                                   # line, the crossing within 10 deg of the outline normal, no copper past the
                                   # land, necked at small two-terminal lands), or "centre" (snapped onto the pad
                                   # centre where legal; the A/B arm). "edge" (the superseded edge rule) reads as
                                   # "centreline". Env HASLAM_PAD_ENTRY when neither the project nor opts set it
    arc_policy="arcs",             # corners of shaped copper (taut, finish): "arcs" (tangent arcs) or "keep45"
                                   # (keep the board's 45/90 style: rule-genealogy R02/R03 keep 45 deg for
                                   # editability, an editing reason, not physics or fab); env HASLAM_ARC_POLICY
    escape_ground_vias=0,          # arm E (routing-stages.md): 1 lays power_copper's ground vias at decap and IC
                                   # ground pads in lastmile.plane_escapes, before routing, so the site is
                                   # reserved; 0: off (power copper fits them afterwards); env HASLAM_ESCAPE_GROUND_VIAS
    escape_band=0,                 # placement (haslam.place.escape_band): the surface escapes of each ball grid
                                   # and fine-pitch ring kept free of parts that are not its own (1: a soft
                                   # annealer term; 2: hard occupancy against every part; 0: off). Off: on
                                   # escape-ab3 (63 merit boards x 3 seeds) soft left open connections unchanged
                                   # (ring boards -1.5%, grid boards +19% in total, per-board median +-0%) and hard
                                   # was worse on the grids (+11%); soft trims ~1 DRC error per run
    escape_band_w=1.0,             # weight of the soft band term (overlap / mean part area, as silk)
    escape_band_scale=1.0,         # band depth per side = scale x escapes on that side x (track + clearance)
    escape_band_max_mm=2.5,        # mm: the deepest band on one side
    escape_ring_pitch=0.5,         # mm: pad rings (QFN, QFP) at most this fine get bands
    power_room=0,                  # 2 reserves only where declared current exceeds class capacity
                                   # placement (haslam.place.power_room): 1 prices the escape box in front of each
                                   # small power pin (w + 2c wide, power_room_len long) as a soft annealer term
                                   # against parts with no pad on its net (as escape_band 1); 0: off. Measured only
                                   # as a post-placement pass so far (power_width_bench, placement arms)
    power_room_w=1.0,              # weight of the soft power-room term (overlap / mean part area, as silk)
    power_room_len=1.5,            # mm: escape box length beyond the pin's outer end
    power_approach=0,              # placement (haslam.place.power_room.ApproachTerm): 1 refines the annealed
                                   # placement with the class-width approach from each small power pin to its
                                   # partner (P2's cost, weighted by class width as the current) as an annealer
                                   # term, kept only when the approach drops >= 20 % and 1 mm, every hot loop stays
                                   # within 1.1 x and the result is legal; 0: off (power_width_bench W4.5)
    power_approach_w=1.0,          # weight: one unit = APPROACH_REF (5 mm) of the heaviest net's approach, priced
                                   # as one physics structure at its budget
    power_approach_moves=400,      # refinement moves per movable part
    power_approach_t0=0.05,        # refinement start temperature, x the main anneal's rule (low: a local repair)
    place_severity="strict_then_level_c",  # placement legality: courtyards, copper-to-edge, rule areas,
                                   # clearance, shorts and hole clearance are errors whatever the project says.
                                   # "strict_then_level_c" (default) places with drawn courtyards and, only when
                                   # that leaves placement errors, again with courtyards at IPC Level C where
                                   # the project waives them (haslam.place.pipeline LADDER); "strict" and
                                   # "level_c" one rung each; "board" follows the project (haslam.place.problem)
    relax_bodies="escalate",       # placement: "escalate" (default) frees a courtyard-less part to its pads only when
                                   # legalization fails (each such overlap a body_overlap block hazard); "off" never;
                                   # "auto" also up front on a board over 95% full (haslam.place.pipeline)
    place_w_cong=0.0,              # placement: weight of the annealer's RUDY + pin-escape congestion term
                                   # (haslam.place.cost.Congestion). Off: the placement-decide-staged A/B (213
                                   # merit boards, k=2) found 0 / 10 / 30 equal (cp1 0.305 / 0.310 / 0.305,
                                   # completion 0.941-0.943), so the simpler setting wins; RUDY also ranks PCB
                                   # routability near chance (docs/research/placement/haslam-routability-estimators.md)
    place_w_chan=3.0,              # placement: weight of the annealer's routing-channel term (pad halos of
                                   # two parts overlapping / mean part area; haslam.place.exact.channel_grid). On with
                                   # both gates below: chan-ladder (96 fresh boards, k 3) opens -13.6 % [-17.7, -9.4],
                                   # legality and DRC guards held (experiments/chan-ladder/VERDICT.md); 0 off
    place_chan_util_gate=1,        # placement: 1 scales place_w_chan by the board's movable-part utilization:
                                   # full at <= 0.65, zero at >= 0.70 (haslam.place.pipeline.util_gate); chan-gate-guard
    place_chan_header_gate=1,      # placement: 1 switches the channel term off on a board with a movable edge header
                                   # that fits nowhere (haslam.place.pipeline.header_gate); chan-ladder
    place_custom_pad_copper=1,     # placement: 1 models a custom pad by its anchor and primitives (problem.pad_lib_rect),
                                   # not its anchor alone: a courtyard-less PCB antenna (dodgeclock A1) was invisible
                                   # copper the placer put parts on. chan-stack-fix: between-part shorts 13 -> 0 on the
                                   # 10 custom-pad ladder boards, opens -0.8 % [-6.2, +5.0], legal 25 -> 27; 0 anchor only
    place_chan_edge=0,             # placement: 1 adds channels between pads and the board edge to the
                                   # channel term (haslam.place.exact.channel_edge_term); off until its A/B
    place_untangle=0,              # placement: 1 runs haslam.place.crossings.untangle after legalization (swaps of
                                   # equal parts and half turns that remove ratsnest crossings). Off until its A/B
                                   # (docs/research/placement/placement-routability-2611.md) says otherwise
    place_w_xing=2.0,              # placement: mm of weighted HPWL one ratsnest crossing costs in the annealer
                                   # (haslam.place.crossings). On: xing-ext-m6 cut crossings to 0.62x with opens,
                                   # DRC and legality unharmed (user decision 2026-11-21: adopted on crossings); 0 off
    place_xing_from=0.25,          # placement: fraction of the anneal schedule after which the crossing term prices
    place_anneal_hard_fixed=1,     # placement: 1 the annealer rejects a move that adds overlap with fixed obstacles or
                                   # cells outside the outline (only the part itself could undo it); 0 a penalty only
    place_anneal_quench=0.1,       # placement: when the anneal ends with overlaps, a legality quench of up to this
                                   # fraction of its planned moves (legality weight lam1 x 10, 100, 1000 at the final
                                   # temperature, violators only), before grid legalization; 0 off
    place_legalize_structures=1,   # placement: 1 legalization windows keep the physics structures: each physics macro (an
                                   # IC with its decaps, crystal, switching cell) moves as one block at its annealed
                                   # offsets (single parts when that window fails), and equal-displacement optima are
                                   # told apart by placement physics (haslam.place.legalize); 0 displacement only
    place_repair_rigid=0.0,        # placement: mm a physics macro (an IC with its decaps, a crystal with its caps) may
                                   # move as one block in the exact repair and the KiCad repair loop, tried before
                                   # its culprit moves alone (haslam.place.exact.move_block); 0 off until its A/B
    finish_return_vias=0.0,        # route finish: 1 adds the `return_vias` part (haslam.route.return_vias: a reference-
                                   # net via next to each signal layer change haslam.physics.return_path finds without
                                   # one); 0 off until its sprint A/B
    place_untangle_x_mm=2.0,       # placement: mm of weighted HPWL one removed crossing may cost in untangle
    place_margin=-1.0,             # placement: routing room between movable parts, mm (Problem.set_margin);
                                   # negative = auto (Problem.auto_margin: 2 x (0.7 - utilization), 0..1 mm).
                                   # auto, gated: margin-gate-m6 (44 dense boards) cut per-attempt opens 14 %
                                   # [-23, -4] with legality and DRC holding (experiments/margin-gate/RESULT-m6.md)
    place_margin_gate=4.0,         # placement: keep place_margin only on boards with at least this many pads per cm²
                                   # per copper layer, else 0 (haslam.place.margin_gate.gate); 0 off
    place_margin_regions=1,        # placement: 1 caps each movable part's margin at its region's own auto margin
                                   # (sub-boards between cutouts and narrow necks, rule-area walls;
                                   # haslam.place.margin_gate.caps); 0 off
    exact_repack=0,                # placement: 1 repacks what the closed loop leaves illegal with CP-SAT on exact
                                   # geometry (haslam.place.repack: the flagged parts and their neighbours jointly,
                                   # kept only if the exact findings fall) when the placement ends with
                                   # findings, on time beyond the placement's own (pipeline.repack_after:
                                   # min(30 s, 10 % of the next stage)). Off until its A/B says otherwise
    anchor_tight=1,                # placement: a big part with no spot free of the fixed geometry is fixed first (place.pipeline)
    place_edge_headers=0,          # placement: 1 pins header rows spanning a board side (Feather, ItsyBitsy, QT Py)
                                   # to a parallel edge before the seed (haslam.place.crowded); off until its test
    place_edge_pose_clear=0,       # placement: 1 makes an edge pin (place_edge_headers / place_edge_slot) keep
                                   # clear of the fixed parts' pads and courtyards, sliding along the edge
    place_edge_header_pairs=0,     # placement: with place_edge_headers, a board whose header fits nowhere
                                   # gets every detected header row pinned, not only that one
    place_edge_slot=0,             # placement: 1 pins every movable part whose courtyard cannot fit the board
                                   # flush along a board side before the seed (haslam.place.crowded.edge_pose)
    place_fine_grid_util=0.0,      # placement: u > 0 places on the next finer grid when utilization exceeds u
    connector_edge=2,              # placement: user-facing connectors haslam places (haslam.place.edge_check:
                                   # USB, barrel, audio, RJ/modular, video/D-sub; at or near 100 % on an
                                   # edge on human boards) 2: pinned to the edge facing out after the seed,
                                   # 1: only the connector_off_edge hazard, 0: neither (audit P4)
    fab="jlcpcb",                  # the fab whose classes clip and label suggested relaxations (escape
                                   # certificates, haslam.route.blocked): haslam.route.fab.PROFILES
    operating="",                  # placement and routing: the board's operating facts (JSON: requirements.thermal
                                   # heat sinks, parts' P_sustained_W; haslam.place.heat); "" none
    heat_pull_w=1.0,               # placement: label-term weight per sustained W pulling a hot part into a region sink
    heat_min_W=0.25,               # placement and routing: parts dissipating less are not pulled (placement) and
                                   # get no thermal vias (routing)
    thermal_vias=1,                # routing (haslam.route.thermal_vias): 1: each part dissipating heat_min_W or more
                                   # gets vias from its thermal pad and pour pads into the same net's copper on
                                   # the other face (a region sink's face, else the net's pour there); 0: off
    width_current_margin=0.0,      # routing (plan): > 0 sizes each net the evaluator's DC plan gives a current
                                   # (haslam.excite.dc.planned_injections at the typical point, the board's facts
                                   # else class priors) to at least the IPC-2221 width (10 C rise, 1 oz) of this
                                   # margin x its current, within its rule limits and power_copper's current_cap
                                   # (3 mm): a width source other than the net class, for boards whose classes
                                   # were never sized for current (width-beyond-class, 2026-11-29). 0: off (class
                                   # widths as before). 3 = power_copper's current_margin.
    width_drop=0,                  # routing (plan): 1 sizes each rail the placer's distribution term prices
                                   # (haslam.physics.distribution.rail_widths: the evaluator's DC plan, rail chains
                                   # through series parts) for its drop budget on this placement: one current density
                                   # dV / (R_s L_max) in all its nets, at least the heat width; within its rule limits
                                   # and power_copper's current_cap. 0: class widths; power copper widens afterwards, a
                                   # track that still burns counts as open and is laid again wide (final_heavy_first).
                                   # On from pdist-pd4 until 2026-12-29 (routed rail drop x0.35, failing rail nets
                                   # 53 -> 19 on 71 boards), before those two steps: with them it cost more open
                                   # connections than it saved (external-fet-power-path.md section 7).
    width_role_floor=0.0,          # routing (plan): > 0 plans every rail, ground and switch node (haslam.circuit.brief
                                   # roles) at least this x its class width, within its rule limits: corpus humans draw
                                   # power nets at a median 1.5x (quartiles 1.0, 2.5) their class width
                                   # (width-beyond-class, 2026-11-29). 0: off. Not on a layer where the net has a
                                   # zone (the pour carries it; a widened track into a pad of that pour starves its
                                   # thermal spokes: starved_thermal on 2 of 53 frontier boards at 71daa02).
    width_role_floor_poured=0,     # 1: width_role_floor also on layers where the net has a zone (as at 71daa02)
    widen_min_loss_uW=1.0,         # routing (haslam.route.power_copper): a power or ground net whose routed copper
                                   # dissipates less than this (uW) under the evaluator's DC plan of the board's facts
                                   # (haslam.excite.dc.planned_injections, typical point) is not widened or grown:
                                   # widening saves at most that loss (bme280-array F46: GND at ~60 uA grown to
                                   # 0.6-3 mm among sensors). A net the plan has no current for is grown as before;
                                   # 0: off
    minimal_copper="",             # routing (haslam.route.power_copper): names of KiCad rule areas (comma-separated,
                                   # glob patterns, e.g. "SENSE,MINCU_*") inside which power copper grows nothing:
                                   # tracks keep their routed width there and vector copper stays out (a thermally
                                   # isolated sensor field, an area the design keeps bare); "" none
    thermal_via_pitch=1.0,         # mm: grid pitch of thermal vias (the board's same-net via pitch still applies)
    thermal_via_max=16,            # thermal vias per part at most
    stage_via_in_pad="warn",       # power-stage synthesis: "warn" | "allow" | "forbid" vias in SMD pads (haslam.stage.options)
    thermal_via_in_pad=1,          # 1: thermal vias inside an exposed pad (as critical routing's plane vias); 0:
                                   # only on the pour around it (for assembly that cannot plug vias in pads)
    escape_fanout=0,               # placement: 1 also reserves the dog-bone via sites of each ball grid on the
                                   # other side (no part there covers them); 0: off
    barrier_split=2,               # placement (haslam.place.barriers): 1 places each region of a board split by voids or
                                   # all-copper track keepouts (panels, HV isolation) on its own, parts staying with their
                                   # net neighbours; 2 also probes first that each region can legalize its parts, moves
                                   # those it cannot, and places the board whole when a region still cannot (fit_split)
                                   # or the merged board collides across regions; 0: off. 2: barrier-fit2-ab-m6 cut
                                   # per-attempt opens 28 % [-42, -13] on 46 split boards, legality and DRC holding
    barrier_net_weight=1.0,        # placement: nets a seed places across a void or an all-copper keepout have this
                                   # weight multiplier in the annealer; 1: off
    zone_pull=0.0,                 # placement (haslam.place.zones): weight of pads off their own net's fixed copper
                                   # zone (all of them off = zone_pull x the seed HPWL), also the seed's pull and
                                   # package pins; 0: off. Off by default: zone-ab (48 boards, 3 seeds) at 3 left
                                   # 4.7 % more open (polarfire, sdi-mipi, nekoink worse): zone nets were 11-51 of
                                   # 168-545 opens without it, the router reaches planes by vias, and the pull cost
                                   # signal routing. Movable pads over their zone after 300 s, off / 1 / 3
                                   # (human): polarfire 139-151 / 268-283 / 265-361 of 465 (387), nekoink
                                   # 52-56 / 108-114 / 115-117 of 226 (196), gecko5 1-2 / 46-52 / 52-55 of 73
                                   # (61); HPWL no worse (polarfire 12.7k at 3 vs 15.8k off, same seed)
    fast_edge_weight=1.5,          # placement: weight multiplier of nets haslam.circuit.edges makes high_speed/fast_edge
                                   # (driver t_r/2 shorter than the board's w + h); 1: treat them as plain signals.
                                   # A trade-off, reported in the place report's 'fast_edge' decision: on 12 boards x
                                   # 2 seeds (intent-fast-nets-edges) 1.5 left 2.3 fewer nets per board over t_r/2
                                   # [-4.0, -1.0] and the fast nets 128 mm shorter [-267, -9], for 116 mm more total
                                   # HPWL [-13, +249] (median +1.2 %); legality, probe opens and physics unchanged
    tht_neck="on",                 # power copper (haslam.route.power_copper, finish's "power" part): "on" necks grown
                                   # copper within neck_len of plated through-hole pads of power and ground nets to
                                   # the width their current needs (neck_rule tht; the routed track's width is kept),
                                   # so wave, selective and iron soldering are not starved of heat; "off": none.
                                   # Env HASLAM_THT_NECK when neither the project nor opts set it
    tht_wide="",                   # refs and ref.pad names (comma-separated, or a list in opts) whose THT pads keep
                                   # wide copper anyway: a heat path, a selectively soldered part (each necked pad
                                   # is a tht_pad_necked hazard naming this setting); env HASLAM_THT_WIDE
    tht_narrow="",                 # refs and ref.pad names whose THT connector pins power copper necks even without a
                                   # DC plan (each one left wide is a tht_pad_kept_wide hazard naming this setting);
                                   # env HASLAM_THT_NARROW
    zone_keepout=1.0,              # placement: weight of pads whose mask opening would bridge another net's
                                   # fixed outer-layer zone or sit in a board-level mask aperture with another
                                   # net (each 0.1 x this; gecko5: all staged DRC errors, 14 -> 0); 0: off
    # placement relations from the intent (haslam.place.relations; llm-relations-input.md). The three switches
    # carry the design's open questions 1 (proposed answer), 2 and 5 (answered by the user)
    relations_mm="sourced",        # Q1: a length ('2 mm') in a relation: 'sourced' takes it (marked assumed without
                                   # a 'source'); 'forbid' allows only tight/close/loose
    relations_vs_physics="physics",  # Q2 (answered 2026-11-22): physics wins: a relation on parts the place terms
                                   # price weighs as weak there, and unmet it is a relation_conflict naming the
                                   # physics; 'tie': relations keep their strength (still a conflict when unmet)
    relations_block="safety",      # Q5 (answered 2026-11-22): an unmet relation blocks only with category 'safety'; 'required' also blocks
                                   # unmet required ones; 'never'
    rel_tight_decap=2.5,           # mm centre to centre, a 0402 decap near its pin: corpus median, p90, loose
    rel_close_decap=4.9,           # (measured-priors.md, decoupling distance priors)
    rel_loose_decap=15.0,
    rel_gap_min=0.5,               # mm: the tightest gap 'tight' asks of other parts
    rel_tight_scale=0.5,           # other parts: gap = scale x sqrt(courtyard area of the smaller member)
    rel_close_scale=2.0,
    rel_loose_scale=6.0,
    rel_w_weak=0.3,                # annealer weight of a soft relation per strength (the label term's; its default
    rel_w_medium=1.0,              # for numbered rows is 1.0); required relations not yet built hard weigh most
    rel_w_strong=3.0,
    rel_w_required=10.0,
    # the bridge's hot-loop stage (haslam.route.hotloop; docs/research/routing/haslam-hot-loops.md), each off
    # until the hotloop A/B; env HASLAM_HOTLOOP_* where neither the project nor opts set them
    hotloop_keepout=0,             # R5: 1 keeps other nets' tracks and vias off the return-plane layer under each
                                   # commutation cell (its hull + hotloop_keepout_mm) in Freerouting, the repair
                                   # rounds and the last mile (a haslam-crit: guard; never in the output)
    hotloop_keepout_mm=1.0,        # mm around the cell's hull the keep-out reaches (haslam.route.hotloop.MARGIN_WHY)
    hotloop_cells=0,               # R1+R2: 1 routes the commutation cells (critical_modules, cells only, priced in
                                   # watts: loss.loop + loss.loop_ac) before Freerouting and locks their copper
    hotloop_vias=0,                # R4: 1 adds return-via arrays at the cells' ground terminals inside that stage
                                   # (turns the cell stage on)
    hotloop_pours=0,               # R3: 1 writes the cells' VIN and PGND hops as zones of their nets (haslam-hl:,
                                   # kept in the output; turns the cell stage on)
    hotloop_keepout_pours=1,       # with hotloop_keepout: 1 also keeps other nets off the loop nets' pours (rail,
                                   # ground, switch node; the return plane always); 0: the return plane only
    hotloop_keepout_loopvias=0,    # with hotloop_keepout: 1 leaves room in each keep-out for the loop's own vias of
                                   # its other nets beside their terminals (a ground keep-out bans rail vias otherwise)
    hotloop_lift="plane",          # how far the escape round may lift a keep-out for a net left open (in order
                                   # corridors, pours, crossing, plane): the last level allowed; "corridors" never
                                   # lets a foreign net through the return plane (it stays open, a decision hazard)
    hotloop_clear=0,               # D: 1 clears each cell's return after routing (haslam.route.hotloop.clear): foreign
                                   # copper on its return and loop-net pour layers under the hull ripped and routed
                                   # elsewhere, kept per cell only when no worse and its quote 5 % better
    hotloop_clear_force=0,         # 1 keeps a cleared cell even when a ripped net finds no other way (left open)
    hotloop_budget_s=120.0,        # s: the cell stage stops starting cells after this (and after 15 % of the budget)
    power_pull="i2r",              # the placer's power terms (haslam.physics.priors.Knobs.power_pull): "i2r" (I^2 R of
                                   # every rail's DC feed, each pad at its planned current), "bulk" (bulk caps to their
                                   # converter), "both", "off"; experiments plx-bulk-pull (converter nets only,
                                   # obd-solar FRICTION #54), rail-place-1 (every rail)
    distribution=1,                # 1: the placer's distribution term (haslam.physics.distribution): rail copper for
                                   # the drop budget, sum of I d^2 against the free width's reach (PD1). On by
                                   # default since pdist-pd4; 0: off.
)


def _project(board_path):
    pro = Path(board_path).with_suffix(".kicad_pro")
    try:
        return json.loads(pro.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError):
        return {}


def board_severities(board_path):
    """DRC rule severities from the board's project file (as KiCad's DRC reads them)."""
    return ((_project(board_path).get("board") or {}).get("design_settings") or {}).get("rule_severities") or {}


def _stated(name, board_path=None, opts=None):
    """(whether the run, the project or opts state the limit `name`, its value: the default where none does)."""
    from haslam.settings import notice, overrides
    run = overrides("").get(name)
    tv = (_project(board_path).get("text_variables") or {}).get("HASLAM_" + name.upper()) if board_path else None
    if run is not None and tv not in (None, "") and str(tv) != str(run):
        notice("setting_overrides_kicad_project", f"--set {name}={run} is used instead of the board project's "
               f"HASLAM_{name.upper()}={tv} (.kicad_pro text variable)", objects=[Path(board_path).name],
               evidence=dict(setting=name, run=run, project=tv))
    for v in (run, tv, (opts or {}).get(name)):
        if v in (None, ""):
            continue
        try:
            return True, float(v)
        except (TypeError, ValueError):
            if isinstance(DEFAULTS[name], str):
                return True, v
    return False, DEFAULTS[name]


def setting(name, board_path=None, opts=None):
    """One of our own limits (DEFAULTS): the run's override (haslam.settings: --set on the command line, whichever
    options dict reached this caller), else the project's HASLAM_<NAME> text variable, else opts[name], else the
    default. Numbers come back as floats; a word (plane_strict_share "odd") as it is, where the default is one too
    (a word for a numeric limit is skipped)."""
    return _stated(name, board_path, opts)[1]


def setting_env(name, board_path=None, opts=None):
    """setting(), with env HASLAM_<NAME> where neither the run, the project nor opts state it. A stated value counts
    also where it equals the default (an A/B's control states it so that no environment can make it the other arm)."""
    import os
    stated, v = _stated(name, board_path, opts)
    if not stated:
        e = os.environ.get("HASLAM_" + name.upper())
        if e not in (None, ""):
            try:
                return float(e)
            except ValueError:
                return e if isinstance(DEFAULTS[name], str) else v
    return v


PAD_ENTRY_MODES = ("centreline", "centre")
ARC_POLICIES = ("arcs", "keep45")


def pad_entry_mode(board_path=None, opts=None):
    """The pad_entry setting ("centreline", rule D, or "centre"): project text variable, opts,
    else env HASLAM_PAD_ENTRY, else the default. The superseded "edge" reads as "centreline"."""
    v = setting_env("pad_entry", board_path, opts)
    v = "centreline" if v == "edge" else v
    return v if v in PAD_ENTRY_MODES else DEFAULTS["pad_entry"]


def arc_policy(board_path=None, opts=None):
    """The arc_policy setting ("arcs" or "keep45"): project text variable HASLAM_ARC_POLICY, opts,
    else env HASLAM_ARC_POLICY, else "arcs"."""
    v = setting_env("arc_policy", board_path, opts)
    return v if v in ARC_POLICIES else DEFAULTS["arc_policy"]


def rule_board(info, board_path, opts=None):
    dru = Path(board_path).with_suffix(".kicad_dru")
    rb = R.build(info["copper"], info["settings"], info["netclasses"], set(info["nets"]),
                 str(dru) if dru.exists() else None)
    # kelu124 pic0rick: clearance "ignore", GND in a 0.5 mm class beside 0.5 mm-pitch pins; the
    # human's tracks pass 0.245 mm from GND pads and DRC passes, ours walled the IC in (45 open)
    sev = board_severities(board_path)
    s = info["settings"]
    mins = {"clearance": s.get("min_clearance", 0.0), "hole_clearance": s.get("hole_clearance", 0.0),
            "edge_clearance": s.get("edge_clearance", 0.0)}
    floor = setting("ignored_clearance_floor", board_path, opts)
    # the same floor holds where a custom rule with severity ignore/warning wins (rules._soften)
    rb.soft_floor = {ct: max(floor, mins.get(ct) or 0.0) for ct in IGNORABLE.values()}
    rb.ignored = {ct: rb.soft_floor[ct] for key, ct in IGNORABLE.items() if _severity_ignored(sev, key)}
    return rb


def _strict_min(rb, ctype, a, b, layer):
    m = R.strictest(rb, ctype, a, b, layer).min or 0.0
    ph = PHYSICAL.get(ctype)
    if ph and ctype not in rb.ignored:
        m = max(m, R.physical(rb, ph, a, b, layer))
    return m


def _severity_ignored(severities, key):
    return severities.get(key) in ("ignore", "warning", "info", "exclusion")


def _width_choice(probe_w, strict, nc_width):
    """Width for a net on a layer: the opt (netclass) width clamped into [min, max]."""
    mn = max(v for v in ((probe_w or [None])[0], strict.min) if v is not None) if (probe_w or strict.min) else 0.0
    mx_c = [v for v in (((probe_w or [None, None, None])[2]), strict.max) if v is not None]
    mx = min(mx_c) if mx_c else None
    # a net KiCad reads as a diff pair (a name ending in P/N, +/-) whose class has no diff-pair width gets opt
    # -1 nm, i.e. none, from KiCad's probe and the implicit "(diff pair)" rule (rules.py): it would route at the
    # minimum (obd-solar /BLK/CMP_INN, CMP_INP at 0.127 mm, not their class's 0.25)
    pos = lambda v: v if v is not None and v > 0 else None   # noqa: E731
    opt = pos((probe_w or [None, None])[1])
    if opt is None:
        opt = pos(strict.opt) if pos(strict.opt) is not None else nc_width
    w = opt if opt is not None else mn
    w = max(w, mn or 0.0)
    if mx is not None and w > mx:
        w = max(mx, mn or 0.0)
    # the board's width, in whole nm inside [min, max] (a DSN grid's rounding would leave a rule
    # finer than it: 0.19079 mm up to 0.1 um is past a 0.19079 max); routers get their own grid
    return fit(w, mn, mx) or w, mn or 0.0, mx


def via_choice(info, rb, net, opt=None, smallest=False):
    """(diameter, drill, ring) of the through via haslam lays for `net`, whole micrometres: the net-class via
    (KiCad's opt; `opt` = (diameter, drill) where the rules hold none) raised to the board's resolved via-diameter,
    hole-size and annular-ring minimums (board setup, net classes, custom rules) and kept under their maximums.
    The class via where it is legal; where it is not, the smallest legal via no smaller than it in either
    dimension (the smallest legal via outright when the class via is under both minimums). `smallest`: ignore
    the class via (the smallest legal via). `info` may lack "probes" (KiCad's own resolution, when run there)."""
    pr = (info.get("probes") or {}).get(net, {}).get("via", {})
    vi = net_item(info, net, "via")
    dia = R.strictest(rb, "via_diameter", vi)
    drl = R.strictest(rb, "hole_size", vi)
    ann = max([R.strictest(rb, "annular_width", vi, None, l).min or 0.0 for l in info["copper"]] +
              [v for v in (pr.get("annulus") or {}).values() if v is not None] + [0.0])
    pd, pdr = pr.get("diameter") or [None, None, None], pr.get("drill") or [None, None, None]
    D_fb, d_fb = opt or (None, None)
    d_min = max(v for v in (pdr[0], drl.min, 0.0) if v is not None)
    d_opt = None if smallest else (pdr[1] if pdr[1] is not None else drl.opt if drl.opt is not None else d_fb)
    d = max(d_opt or d_min, d_min)
    d_max = min([v for v in (pdr[2], drl.max) if v is not None] or [None]) if (pdr[2] or drl.max) else None
    if d_max is not None and d > d_max:
        d = max(d_max, d_min)
    D_min = max(v for v in (pd[0], dia.min, 0.0) if v is not None)
    D_opt = None if smallest else (pd[1] if pd[1] is not None else dia.opt if dia.opt is not None else D_fb)
    D = max(D_opt or D_min, D_min, d + 2 * ann)
    D_max = min([v for v in (pd[2], dia.max) if v is not None] or [None]) if (pd[2] or dia.max) else None
    if D_max is not None and D > D_max:
        D = max(D_max, D_min, d + 2 * ann)
    # whole micrometres (the DSN's via names carry them) inside the rule's limits; finer only
    # where the limits hold no micrometre
    # where contradictory limits leave nothing, the minimum wins, as before
    d = fit(d, d_min, d_max, UM, "up") or up(d, UM)
    D = fit(D, max(D_min, d + 2 * ann), D_max, UM, "up") or up(max(D, d + 2 * ann), UM)
    return D, d, (D - d) / 2


_via_choice = via_choice


def via_class_check(info, rb, net, opt=None):
    """None when the net-class via of `net` (as via_choice reads it) is the via haslam lays; else dict(netclass,
    class_via=(D, d), via=(D, d), why=[...]): the rules it breaks and the legal via laid instead."""
    vi = net_item(info, net, "via")
    dia = R.strictest(rb, "via_diameter", vi)
    drl = R.strictest(rb, "hole_size", vi)
    D0 = dia.opt if dia.opt is not None else (opt or (None, None))[0]
    d0 = drl.opt if drl.opt is not None else (opt or (None, None))[1]
    if not D0 or not d0:
        return None
    D, d, _ring = via_choice(info, rb, net, opt)
    if abs(D - D0) < UM / 2 and abs(d - d0) < UM / 2:
        return None
    ann = max([R.strictest(rb, "annular_width", vi, None, l).min or 0.0 for l in info["copper"]] + [0.0])
    why = []
    if drl.min and d0 < drl.min - 1e-9:
        why.append(f"drill {d0:g} < minimum hole {drl.min:g}")
    if drl.max is not None and d0 > drl.max + 1e-9:
        why.append(f"drill {d0:g} > maximum hole {drl.max:g}")
    if dia.min and D0 < dia.min - 1e-9:
        why.append(f"diameter {D0:g} < minimum via diameter {dia.min:g}")
    if dia.max is not None and D0 > dia.max + 1e-9:
        why.append(f"diameter {D0:g} > maximum via diameter {dia.max:g}")
    if (D0 - d0) / 2 < ann - 1e-9:
        why.append(f"annular ring {(D0 - d0) / 2:g} < minimum {ann:g}")
    return dict(netclass=info["nets"].get(net, {}).get("netclass", "Default"), class_via=(D0, d0), via=(D, d),
                why=why or ["the board's rules"])


def width_notice(netclass, class_w, w, lo, hi, nets=None):
    """Record (haslam.settings.notice) that a net class's track width is outside the board's resolved [min, max] and
    haslam lays the clamped width (width_choice); the message text, for notes."""
    from haslam.settings import notice
    lim = f"minimum {lo:g}" + (f", maximum {hi:g}" if hi is not None else "")
    msg = (f"net class {netclass!r}: its track width {class_w:g} mm is outside the board's own rules ({lim} mm); "
           f"haslam lays {w:g} mm")
    notice("netclass_width_replaced", msg, objects=[f"netclass:{netclass}"] + list(nets or [])[:5],
           evidence=dict(netclass=netclass, class_mm=class_w, laid_mm=w, min_mm=lo, max_mm=hi))
    return msg


def via_notice(rep, nets=None):
    """Record (haslam.settings.notice; the command line reports it among the hazards) that a net class's via breaks
    the board's own rules and haslam lays the legal via of via_choice instead; the message text, for notes."""
    from haslam.settings import notice
    (D0, d0), (D, d) = rep["class_via"], rep["via"]
    msg = (f"net class {rep['netclass']!r}: its via {D0:g} / {d0:g} mm breaks the board's own rules "
           f"({'; '.join(rep['why'])}); haslam lays {D:g} / {d:g} mm, the smallest legal via no smaller than the "
           f"class via, on its nets")
    notice("netclass_via_replaced", msg, objects=[f"netclass:{rep['netclass']}"] + list(nets or [])[:5],
           evidence=dict(netclass=rep["netclass"], class_via=list(rep["class_via"]), laid_via=list(rep["via"]),
                         why=list(rep["why"])))
    return msg


# ----------------------------------------------------------------------------- planning
def _no_widths(what, e):
    """Record that `what` failed, so tracks keep their net class's width: the route goes on, the report says so."""
    from haslam.settings import notice
    notice("current_widths_unknown", f"{what} failed ({type(e).__name__}: {e})"[:200] + ": the tracks it would have "
           "widened for their current keep their net class's width", evidence=dict(error=type(e).__name__),
           severity="warn")


def current_widths(board_path, opts, copper):
    """{net: {layer: mm}}: the IPC-2221 width of width_current_margin x each net's DC-plan current (the sum of the
    current the plan injects into the net's pads), outer or inner copper by layer; {} when off or without a plan."""
    margin = float(setting("width_current_margin", board_path, opts))
    if margin <= 0 or board_path is None:
        return {}
    from haslam.board.kicad_file import load
    from haslam.excite import dc as DC
    from . import power_copper as PC
    try:
        board = load(board_path)
    except Exception as e:      # noqa: BLE001 - no board model: class widths, never a failed route
        _no_widths("reading the board for the current of its nets", e)
        return {}
    try:
        facts = None
        try:
            from haslam.excite.beliefs import board_facts
            facts = board_facts(PC._operating(board_path), str(board_path))
        except Exception as e:  # noqa: BLE001 - no facts: the plan's class priors
            from haslam.settings import notice
            facts = None
            notice("operating_facts_unread", f"reading the board's operating facts failed ({type(e).__name__}: {e})"[:200]
                   + ": track widths rest on class priors for the currents", evidence=dict(error=type(e).__name__),
                   severity="warn")
        inj = DC.planned_injections(board, facts) or {}
    except Exception as e:      # noqa: BLE001 - no plan: class widths, never a failed route
        _no_widths("the DC plan of the nets' currents", e)
        inj = {}
    stated = (opts or {}).get("stage_feeds")    # held power stages state their nets' currents (haslam.stage.integrate)
    if stated:
        inj = dict(inj, **stated)
    if not inj:
        return {}
    net_of = {f"{f.ref}.{q.number}": q.net for f in board.footprints for q in f.pads if q.net}
    amps = {}
    for tok, a in inj.items():
        if a > 0 and net_of.get(tok):
            amps[net_of[tok]] = amps.get(net_of[tok], 0.0) + a
    outer = {copper[0], copper[-1]} if copper else set()
    cap = PC.DEFAULTS["current_cap"]
    return {n: {l: min(cap, PC.ipc_width(margin * a, external=l in outer)) for l in copper} for n, a in amps.items()}


def drop_widths(board_path, opts, copper):
    """{net: {layer: mm}}: the drop width of each rail the distribution term prices (width_drop), {} when off."""
    return drop_targets(board_path, opts, copper)[0]


def _facts_of(board_path):
    """The board's operating facts ({} without any, or where they cannot be read: said by the plan that needs them)."""
    from haslam.excite.beliefs import board_facts
    from . import power_copper as PC
    try:
        return board_facts(PC._operating(board_path), str(board_path)) or {}
    except Exception as e:      # noqa: BLE001 - no facts: the plan's currents alone
        _no_widths("reading the currents the facts state for nets", e)
        return {}


def _rated_widths(board_path, board):
    """Planning targets for rated conductors, including nets absent from the DC model."""
    from .electrical import loads
    ratings = loads(board_path)
    if not ratings:
        return {}
    from haslam.excite import dc
    from haslam.intent import facts
    from haslam.physics.distribution import ipc_width_mm, outer_cu_mm
    doc, _ = facts.for_board(board_path)
    requirements = (facts.facts_of(doc) or {}).get("requirements") or {}
    rise = float(requirements.get("dT_max_K") or dc.DT_MAX)
    thickness = outer_cu_mm(board)
    nets = {p.net for f in board.footprints for p in f.pads}
    return {n: ipc_width_mm(a, rise, thickness) for n, a in ratings.items() if n in nets}


def drop_targets(board_path, opts, copper):
    """({net: {layer: mm}}, {net: mm}, [net]): drop_widths; each rail's need (rail_targets: its drop and heat width,
    without the widening toward its feed width) and each ground's (distribution.ground_needs: the heat width of the
    current the DC plan returns through it, which is also its width), each switch node's (the inductor current's heat
    width) and each net's whose current the facts state (nets.<net>.I_A), all within power_copper's current_cap;
    and the grounds whose current rests on a class prior (assumed). ({}, {}, []) when off."""
    if not float(setting("width_drop", board_path, opts)) or board_path is None:
        return {}, {}, []
    from . import power_copper as PC
    board = brief = None
    try:
        from haslam.board.kicad_file import load
        from haslam.circuit.brief import build
        from haslam.physics.distribution import rail_targets
        from haslam.physics.place_terms import Terms
        from haslam.physics.priors import Knobs
        board = load(board_path)
        brief = build(board)
        T = Terms(board, brief, knobs=Knobs(distribution=True, jit='off'))
        tn = rail_targets(T, {f.uuid: (f.x, f.y, f.rot, f.side) for f in board.footprints})
    except Exception as e:      # noqa: BLE001 - retain independent declared loads
        _no_widths("the drop and heat width of the rails", e)
        if board is None:
            return {}, {}, []
        tn = {}
    try:
        from haslam.physics.distribution import ground_needs
        # a switch node carries its converter's inductor current: its heat width too, and no more (its area couples)
        gnd = {n for n, r in ((brief or {}).get("nets") or {}).items() if (r or {}).get("role") in ("ground", "switch_node")}
        gn = ground_needs(board, gnd) if gnd else {}
    except Exception as e:      # noqa: BLE001 - no DC plan: grounds without a need
        _no_widths("the heat width of the grounds", e)
        gn = {}
    cap = PC.DEFAULTS["current_cap"]
    need = {n: min(cap, nd) for n, (_, nd) in tn.items()}
    widths = {n: {l: min(cap, w) for l in copper} for n, (w, _) in tn.items()}
    from haslam.physics.distribution import ipc_width_mm, outer_cu_mm
    from haslam.excite.dc import DT_MAX
    facts = _facts_of(board_path)
    dT = float((facts.get("requirements") or {}).get("dT_max_K") or DT_MAX)
    for n, a in PC.stated_net_currents(facts).items():
        # a current the facts state for the net itself (nets.<net>.I_A): at least its heat width
        w = min(cap, ipc_width_mm(a, dT, outer_cu_mm(board)))
        need[n] = max(need.get(n, 0.0), w, min(cap, gn.pop(n, (0.0, False))[0]))
        widths[n] = {l: max(need[n], widths.get(n, {}).get(l, 0.0)) for l in copper}
    for n, (nd, _) in gn.items():
        if n not in need:
            # a ground's width is its need: the return current's heat width (no drop budget of its own here)
            need[n] = min(cap, nd)
            widths[n] = {l: need[n] for l in copper}
    # Rated current is a sizing scenario, not an injection on each branch.
    # Preserve stronger drop targets. Realized branch currents still need the
    # post-route field check, including when a pad requires a neck.
    for n, w in _rated_widths(board_path, board).items():
        need[n] = max(need.get(n, 0.0), min(cap, w))
        widths[n] = {l: max(widths.get(n, {}).get(l, 0.0), need[n]) for l in copper}
    return (widths, need,
            sorted(n for n, (_, assumed) in gn.items() if assumed and n not in tn))

def pad_share_width(plan, pad, width):
    """The part of `width` (mm, what the whole current of the pad's net asks) that the pad's own current asks, at least
    the net's class width (Plan.pad_shares); `width` for a pad that may carry it all. pad: an info record."""
    floor, on = (getattr(plan, "pad_shares", None) or {}).get(pad.get("net")) or (None, {})
    share = on.get(f"{pad.get('ref')}-{pad.get('number') or pad.get('pin')}")
    return width if share is None or not width else min(width, max(floor, share * width))


def pad_shares(p, board_path):
    """{net: (floor mm, {"REF-NUM": share})} for the nets drawn wider than their class for their current
    (p.current_widths): each light pad's share of that current (haslam.physics.distribution.pad_shares), and the class
    width its connection gets. {} without a DC plan: every connection of the net at its whole width."""
    wide = {n: max(w2 for _, w2 in ls.values()) for n, ls in p.current_widths.items() if n in p.current_nets}
    if not wide or board_path is None:
        return {}
    try:
        from haslam.board.kicad_file import load
        from haslam.physics import distribution as D
        board = load(board_path)
        facts = _facts_of(board_path)
        above = _stated_above_plan(board_path, board, facts)
        floors = {n: up(max(w for w, _ in p.current_widths[n].values())) for n in wide}
        got = D.pad_shares(board, {n: max(wide[n], p.current_nets[n]) for n in wide if n not in above}, floors, facts)
    except Exception as e:      # noqa: BLE001 - the nets keep their whole width
        _no_widths("the current of each pad", e)
        return {}
    return {n: (floors[n], s) for n, s in sorted(got.items())}


def _stated_above_plan(board_path, board, facts):
    """The nets whose stated or rated current sets their width: no plan says how it parts over their pads."""
    from . import power_copper as PC
    return set(PC.stated_net_currents(facts)) | set(_rated_widths(board_path, board))


def current_nets(p, need):
    """{net: mm}: every routed net with a planned current (`need`, drop_targets: the width its current asks of the
    copper, without the widening toward the feed width), rounded up to the grid. The fork never starts such a net
    necked, necks it down at pins, and retries a connection that fails at class width at this width before the
    neck where it lies between the two (autorouter.current_net_widths_um). No neck width: no necked retry or
    start, none."""
    if not p.neck_width:
        return {}
    routed = {n for rc in p.classes.values() for n in rc.nets}
    return {n: up(w) for n, w in need.items() if w and w > 0 and n in routed}


def role_nets(board_path, opts):
    """{net: layers it has a zone on} for the rails, grounds and switch nodes of the board's circuit brief when
    width_role_floor > 0, else {}. With width_role_floor_poured, the zone layers are left empty (floor everywhere)."""
    if float(setting("width_role_floor", board_path, opts)) <= 0 or board_path is None:
        return {}
    try:
        from haslam.board.kicad_file import load
        from haslam.circuit.brief import build
        board = load(board_path)
        brief = build(board)
    except Exception as e:      # noqa: BLE001 - no brief: class widths
        _no_widths("the circuit brief that names rails, grounds and switch nodes", e)
        return {}
    poured = {}
    if not float(setting("width_role_floor_poured", board_path, opts)):
        for z in board.zones:
            if z.net:
                poured.setdefault(z.net, set()).update(z.layers or ())
    return {n: poured.get(n, set()) for n, r in (brief.get("nets") or {}).items()
            if (r or {}).get("role") in ("rail", "ground", "switch_node")}


def _current_width(w, mn, mx, need):
    """The planned width raised to `need` (None: unchanged), kept inside [mn, mx]."""
    if need is None or need <= w:
        return w
    w2 = max(need, mn or 0.0)
    if mx is not None:
        w2 = min(w2, mx)
    return max(w, fit(w2, mn, mx) or w2)


WIDTH_SETTINGS = ("width_current_margin", "width_role_floor")   # the limits that can draw a net wider than its class


def _width_notice(net, layer, netclass, w, w2, board_path, opts):
    """A net drawn wider than its KiCad net class asks: done as the settings say, and said (haslam.settings.notice)."""
    from haslam.settings import notice
    why = ", ".join(f"{k}={setting(k, board_path, opts):g}" for k in WIDTH_SETTINGS
                    if setting(k, board_path, opts) != DEFAULTS[k]) or "a width setting"
    notice("setting_overrides_kicad_net_class", f"net {net}: tracks planned {w2:.3g} mm wide on {layer}, wider than "
           f"its KiCad net class {netclass!r} ({w:.3g} mm), by {why}", objects=[net],
           evidence=dict(net=net, layer=layer, netclass=netclass, class_mm=w, planned_mm=w2))


def _net_selectors(condition, distinct_names):
    """One-sided net predicates needed before taking a class representative.

    In a pair rule such as A.NetName == 'X' && B.NetName == 'Y', evaluating
    the whole condition with B absent never distinguishes X or Y. Keep the
    two selectors separately, including when guarded by a layer, geometry
    or type check. A union of names on one side stays a single selector.
    A comparison with a dynamic operand needs the actual net identity.
    """
    def visit(node):
        op = node[0]
        if op in ("and", "or", "not"):
            children = [visit(child) for child in node[1:]]
            side = children[0][0]
            if side and all(s == side for s, _ in children):
                return side, [node]
            return None, [expr for _, exprs in children for expr in exprs]
        if op == "cmp":
            # A.Net != B.Net is constant for any two different nets. Keep
            # them together so a pad on the representative still gets a
            # distinct peer. Name matching may fold case or expand a glob.
            if (distinct_names and node[1] in ("==", "!=")
                    and all(p[0] == "prop" and p[2].lower() in R._NET_PROPS for p in node[2:])
                    and node[2][2].lower() == node[3][2].lower()
                    and {p[1].upper() for p in node[2:]} == {"A", "B"}):
                return None, []
            for prop, value in ((node[2], node[3]), (node[3], node[2])):
                if (prop[0] == "prop" and prop[2].lower() in R._NET_PROPS
                        and value[0] == "str"):
                    return prop[1], [node]
        if op == "call":
            if node[2].lower() == "indiffpair" and all(arg[0] == "str" for arg in node[3]):
                return node[1], [node]
            if node[2].lower() == "iscoupleddiffpair":
                return None, []   # both coupled and uncoupled pairs are sampled below
        reads = set()
        R._reads(node, reads)
        return None, [None] if ("item", "net") in reads else []

    return visit(condition)[1]


def unheld_rules(info, rb, sev=None):
    """Hazards for the custom rules KiCad's DRC checks and the plan does not hold, or only in part: creepage;
    physical_clearance / physical_hole_clearance within one net and inside areas (pair_clearances holds them between
    nets); disallow of a net's vias, and of tracks or vias by an area named in the condition (KiCad's drawn rule areas
    are obstacles). Rules that are not error severity, or whose check the project turns off, are left out."""
    from haslam import hazards as H
    sev, cu, nets = sev or {}, info["copper"], [n for n in info["nets"] if n]
    checked = {"creepage": "creepage", "physical_clearance": "clearance", "physical_hole_clearance": "hole_clearance",
               "disallow": "items_not_allowed"}
    met = {}    # what is not held -> ([rule names], [mm], {nets})

    def note(kind, rule, mm=None, on=()):
        names, vals, ns = met.setdefault(kind, ([], [], set()))
        names.append(rule.name or "(unnamed)")
        vals.extend([mm] if mm is not None else [])
        ns.update(on)
    for rule in rb.rules:
        if rule.source != "custom" or str(rule.severity or "error").lower() in R.NON_ERROR:
            continue
        area = rule.condition is not None and R.in_area(rule.condition)
        for c in rule.constraints:
            if c.type not in checked or _severity_ignored(sev, checked[c.type]):
                continue
            if c.type != "disallow":
                if c.min:
                    note("creepage" if c.type == "creepage" else "physical_area" if area else "physical", rule, c.min)
            elif area and {"track", "via", "through_via"} & set(c.items):
                note("disallow_area", rule)
            elif {"via", "through_via"} & set(c.items):     # haslam lays through vias only
                off = [n for n in nets if any(
                    R.matches_item(rb, rule, "disallow", net_item(info, n, "via", l), l) for l in cu)]
                if off:
                    note("disallow_via", rule, on=off)
    say = dict(
        creepage=("warn", "safety", "creepage rules are not held by the router (it holds the clearance rules, which "
                  "do not see a path along the board's surface)",
                  "Read the creepage errors of the board's DRC; a clearance rule of the same size between the same nets "
                  "is held."),
        physical=("info", "electrical", "physical clearance rules are held between different nets only, not between "
                  "copper of one net", "Read the clearance errors of the board's DRC."),
        physical_area=("warn", "electrical", "physical clearance rules limited to an area are not held by the router",
                       "Read the clearance errors of the board's DRC, or use a clearance rule for the area."),
        disallow_area=("warn", "electrical", "rules that disallow tracks or vias in an area named in their condition are "
                       "not held by the router", "Draw the area as a rule area that itself keeps out tracks or vias; "
                       "the router holds those."),
        disallow_via=("warn", "electrical", "rules that disallow vias on some nets are not held by the router",
                      "Read the items_not_allowed errors of the board's DRC; a rule area that keeps out vias is held."))
    out = []
    for kind, (names, vals, ns) in met.items():
        severity, category, text, fix = say[kind]
        out.append(H.make(f"rule_not_held_{kind}", severity, category, f"{len(names)} custom {text}.",
                          objects=sorted(set(names)) + sorted(ns), fix=fix,
                          evidence=dict(rules=len(names), **({"largest_mm": max(vals)} if vals else {}),
                                        **({"nets": len(ns)} if ns else {}))))
    return out


def plan(info, board_path, opts=None):
    """The routing plan for a board (see the module docstring)."""
    opts = dict(opts or {})
    rb = rule_board(info, board_path, opts)
    cu = list(info["copper"])
    p = Plan(copper=cu, rule_board=rb)
    p.stage_soft = list(opts.get("stage_soft") or [])
    p.pad_entry = pad_entry_mode(board_path, opts)
    p.arc_policy = arc_policy(board_path, opts)
    sev = opts.get("severities") or {}
    s = info["settings"]

    # ---- per-net limits and signatures
    nets = [n for n in info["nets"] if n]
    custom_net_rules = [r for r in rb.rules if not r.implicit and r.text and
                        any(k in r.text.lower() for k in ("net", "indiffpair", "fromto", "memberof"))]
    distinct_names = len({n.lower() for n in nets}) == len(nets) and not any(R._wild(n) for n in nets)
    selectors = [s for r in custom_net_rules if r.condition for s in _net_selectors(r.condition, distinct_names)]
    sig_of, per_net = {}, {}
    by_current = current_widths(board_path, opts, cu)
    drop_w, drop_need, p.need_assumed = drop_targets(board_path, opts, cu)
    for n, ws in drop_w.items():
        by_current[n] = {l: max(w, by_current.get(n, {}).get(l, 0.0)) for l, w in ws.items()}
    floor_k, by_role = float(setting("width_role_floor", board_path, opts)), role_nets(board_path, opts)
    p.current_widths = {}
    via_checked = {}
    for net in nets:
        pr = info["probes"].get(net, {})
        nc_name = info["nets"][net]["netclass"]
        nc = info["netclasses"].get(nc_name, {})
        widths, wmin, wmax = {}, {}, {}
        for l in cu:
            ti = net_item(info, net, "track", l, width=None)
            strict = R.strictest(rb, "track_width", ti, None, l)
            w, mn, mx = _width_choice((pr.get("track") or {}).get(l, {}).get("width"), strict, nc.get("track_width"))
            cw = nc.get("track_width")
            if cw and (cw < mn - 1e-6 or (mx is not None and cw > mx + 1e-6)) and ("trk", nc_name) not in via_checked:
                via_checked[("trk", nc_name)] = True        # a class width the board's rules refuse: said once
                width_notice(nc_name, cw, w, mn, mx, [net])
            need = by_current.get(net, {}).get(l)
            if net in by_role and l not in by_role[net]:
                need = max(need or 0.0, floor_k * w)
            if need:
                w2 = _current_width(w, mn, mx, need)
                if w2 > w:
                    p.current_widths.setdefault(net, {})[l] = (w, w2)
                    _width_notice(net, l, nc_name, w, w2, board_path, opts)
                w = w2
            widths[l], wmin[l], wmax[l] = w, mn, mx
        D, d, ring = _via_choice(info, rb, net)
        if nc_name not in via_checked:      # a class via the board's rules refuse: said once per class
            via_checked[nc_name] = via_class_check(info, rb, net)
            if via_checked[nc_name]:
                via_notice(via_checked[nc_name], [net])
        dp = R.diff_base(net) is not None and R.complement_net(net) in info["nets"]
        # Each selector mentions only one side. Supply this net to either side.
        item = net_item(info, net, "track", cu[0], widths[cu[0]])
        ctx = R.Ctx(item, item, cu[0], "", False, rb)
        rsig = [net if s is None else R.truth(R.ev(s, ctx)) for s in selectors]
        for r in custom_net_rules:
            for kind in ("track", "via"):
                it = net_item(info, net, kind, cu[0], widths[cu[0]])
                try:
                    rsig.append(R.truth(R.ev(r.condition, R.Ctx(it, None, cu[0], "", False, rb)))
                                if r.condition is not None else True)
                except KeyError:
                    rsig.append(None)
        # layers a custom rule disallows this net's tracks on (KiCad's items_not_allowed): the class keeps off them
        off = tuple(l for l in cu if R.disallowed(rb, net_item(info, net, "track", l, widths[l]), l, "track"))
        if len(off) == len(cu):
            off = ()        # disallowed everywhere: no layer to restrict to; KiCad reports it whatever we do
        sig = (nc_name, dp, tuple(widths[l] for l in cu), (D, d), tuple(rsig), off)
        sig_of[net] = sig
        per_net[net] = dict(widths=widths, wmin=wmin, wmax=wmax, via=(D, d), ring=ring, off=off)
    groups = {}
    for net in nets:
        groups.setdefault(sig_of[net], []).append(net)
    # class names: haslam_<netclass>[_k]; never Freerouting's default class (see translate)
    order = sorted(groups.items(), key=lambda kv: (kv[0][0] != "Default", -len(kv[1]), kv[0][0]))
    used = set()
    for i, (sig, members) in enumerate(order):
        name = _class_name(sig[0], used)
        used.add(name)
        members = sorted(members)
        w = per_net[members[0]]["widths"]
        off = per_net[members[0]]["off"]
        rc = RoutingClass(name=name, nets=members, netclass=sig[0], widths=dict(w), via=per_net[members[0]]["via"],
                          rep=members[0], rep2=members[1] if len(members) > 1 else "",
                          layers=[l for l in cu if l not in off] if off else None,
                          limits={l: (max(per_net[n]["wmin"][l] for n in members),
                                      min((per_net[n]["wmax"][l] for n in members
                                           if per_net[n]["wmax"][l] is not None), default=None)) for l in cu})
        p.classes[name] = rc
        for n in members:
            p.net_class[n] = name
    if not p.classes:  # a board with no nets still needs a class
        nc = info["netclasses"].get("Default", {})
        w = up(max(nc.get("track_width") or 0.0, s.get("min_track", 0.0)) or 0.2)
        dr = max(nc.get("via_drill") or 0.3, s.get("min_drill", 0.0))
        p.classes["haslam_Default"] = RoutingClass("haslam_Default", [], "Default", {l: w for l in cu},
                                                  (max(nc.get("via_diameter") or 0.6, s.get("min_via", 0.0),
                                                       dr + 2 * s.get("min_annular", 0.0)), dr))
    # Freerouting retries a connection it failed at min(class width, neck width) along its
    # whole length (one value for every class): the neck is the largest minimum (legal for
    # every class); with no minimum at all, the narrowest class width, so that a class wider
    # than its pads (a 0.64 mm USB class into a 0.5 mm pitch connector) still connects
    widths_all = [w for rc in p.classes.values() for w in rc.widths.values() if w]
    neck = max([v for pn in per_net.values() for v in pn["wmin"].values()] + [0.0])
    p.min_width = up(neck) if neck > 0 else 0.0
    if neck <= 0:
        neck = min(widths_all or [0.0])
    if neck > 0 and any(w > neck + 1e-9 for w in widths_all):
        p.neck_width = up(neck)
    # the narrowest class width (legal for every class: each class width is >= its own minimum, and the
    # neck only narrows a class wider than it); bridge.router_settings' neck_floor "class" necks there
    p.class_floor = up(min(widths_all)) if widths_all and min(widths_all) >= neck else 0.0
    p.current_nets = current_nets(p, drop_need)
    p.pad_shares = pad_shares(p, board_path)

    # ---- class pair requirements: tracks and vias of R vs S, per layer
    names = sorted(p.classes)
    req = {}   # (R, S, layer) -> dict(ww, wv, vw, vv)
    for i, a in enumerate(names):
        for b in names[i:]:
            ra, rbc = p.classes[a], p.classes[b]
            na = ra.rep
            nb = rbc.rep if a != b else ra.rep2
            if not na or not nb:
                continue
            # a coupled diff pair's clearance is its gap (KiCad's implicit "diff pair" rule),
            # above or below the class clearance every other pair of the two classes needs
            # (bms-c1: /BAT- and /BAT+ represented Default_2 x HV at 0.25 mm, and Freerouting
            # laid /BAT- 0.28 mm from a /PACK+ via where KiCad wants HV's 0.3 mm): one coupled
            # and one uncoupled pair of the two classes, when they have them, the strictest kept
            pairs = [(na, nb)]
            for want in (True, False):
                if _coupled(na, nb) != want:
                    alt = next(((x, y) for x in ra.nets for y in rbc.nets
                                if x and y and x != y and _coupled(x, y) == want), None)
                    if alt is not None:
                        pairs.append(alt)
            for l in cu:
                rs = [pair_clearances(info, rb, x, y, l, ra.widths[l], rbc.widths[l], ra.via, rbc.via) for x, y in pairs]
                req[(a, b, l)] = {k: max(r[k] for r in rs) for k in rs[0]}
    # same-net via pairs: hole-to-hole between two vias of one net (Freerouting has no
    # clearance within a net; recorded so the repair loop knows what to look for)
    for n in names:
        rc = p.classes[n]
        if rc.rep:
            va = net_item(info, rc.rep, "via")
            h = _strict_min(rb, "hole_to_hole", va, dict(va), None)
            p.notes.setdefault("same_net_via_pitch", {})[n] = up(h + rc.via[1])
    for (a, b, l), r in req.items():
        p.matrix[(a, b, l)] = (up(max(r["ww"], EPS_SHORT)), up(max(r["wv"], r["vw"], EPS_SHORT)),
                               up(max(r["vv"], EPS_SHORT)))

    # ---- pins
    pin_req = {}
    outside = opts.get("pad_shapes") == "outside"
    pad_vec = {i: _pad_requirements(info, rb, p, pad, sev, outside=outside)
               for i, pad in enumerate(info["pads"]) if pad.get("pin") and pad.get("layers")}
    # solder-mask openings drawn as graphics: keepouts, and around the pads they expose a
    # clearance raised to cover the opening where a keepout would shut the pad in
    mask_obs = _mask_openings(info, p, sev, pad_vec, outside)
    for i, vec in pad_vec.items():
        pad = info["pads"][i]
        key = tuple(sorted(vec.items()))
        cls = pin_req.get(key)
        if cls is None:
            cls = f"haslam_pin{len(pin_req)}"
            pin_req[key] = cls
            p.obstacle_classes[cls] = ObstacleClass(cls, dict(vec))
        p.pin_class[(pad["comp"], pad["pin"])] = cls
        if not outside:
            # the DSN shape lies inside the real copper (chords of rounded corners, a custom pad's
            # first outline): the class above adds the largest excess on every side. For exact
            # checks against the real copper (critical_space.Space) the requirement without it
            dsn, real = _pad_shapes(pad)
            if any(_excess(real.get(l), dsn) > 1e-6 for l in pad["layers"]):
                p.pin_exact[(pad["comp"], pad["pin"])] = _pad_requirements(info, rb, p, pad, sev, outside=True)

    # ---- obstacles
    _obstacles(info, rb, p, sev, opts)
    p.obstacles.extend(mask_obs)

    # ---- the board outline (Freerouting applies one value to every class)
    edge_vals = [v[0] for v in p.obstacle_classes.get("haslam_edge", ObstacleClass("", {})).values.values()]
    p.edge_clearance = max(edge_vals) if edge_vals else s.get("edge_clearance", 0.0)
    p.notes["unsupported_functions"] = sorted(rb.unsupported)
    p.notes["rule_errors"] = list(rb.errors)
    p.unheld_rules = unheld_rules(info, rb, sev)
    if rb.dru_rejected:
        p.notes["dru_rejected"] = rb.dru_rejected   # KiCad drops the file: no custom rules applied

    # ---- per-pad entry rules: rule D, necks, current, mask web (PadRule)
    _pad_rules(info, p, board_path, opts, sev)
    return p


def _coupled(na, nb):
    """Whether nets na and nb form a diff pair as KiCad matches them (AB.isCoupledDiffPair)."""
    return bool(na and nb and R.diff_base(na) is not None and R.complement_net(na) == nb)


def pair_clearances(info, rb, na, nb, layer, wa=None, wb=None, via_a=None, via_b=None):
    """KiCad's requirements between copper of nets `na` and `nb` on `layer`, in mm:
    dict(ww, wv, vw, vv) for track-track, track of a - via of b, via of a - track of b and
    via-via, with hole clearance taken through each via's annular ring and hole-to-hole
    through both drills; a diff pair's own gap raises track-track. `wa`, `wb` are the track
    widths (rules may test Width) and `via_a`, `via_b` the vias as (diameter, drill)."""
    l = layer
    Da, da = via_a or (0.0, 0.0)
    Db, db = via_b or (0.0, 0.0)
    ringa, ringb = (Da - da) / 2, (Db - db) / 2
    ta = net_item(info, na, "track", l, wa)
    tb = net_item(info, nb, "track", l, wb)
    va, vb = net_item(info, na, "via", l), net_item(info, nb, "via", l)
    ww = _strict_min(rb, "clearance", ta, tb, l)
    wv = max(_strict_min(rb, "clearance", ta, vb, l), _strict_min(rb, "hole_clearance", ta, vb, l) - ringb)
    vw = max(_strict_min(rb, "clearance", va, tb, l), _strict_min(rb, "hole_clearance", tb, va, l) - ringa)
    vv = max(_strict_min(rb, "clearance", va, vb, l),
             _strict_min(rb, "hole_to_hole", va, vb, None) + (da + db) / 2 - (Da + Db) / 2,
             _strict_min(rb, "hole_clearance", va, vb, l) - ringb,
             _strict_min(rb, "hole_clearance", vb, va, l) - ringa)
    if R.diff_base(na) is not None and R.complement_net(na) == nb:
        gap = R.strictest(rb, "diff_pair_gap", ta, tb, l).min or 0.0
        ww = max(ww, gap)
    return dict(ww=ww, wv=wv, vw=vw, vv=vv)


def _class_name(netclass, used):
    base = "haslam_" + "".join(ch if ch.isalnum() else "_" for ch in netclass)[:40]
    name, k = base, 1
    while name in used:
        k += 1
        name = f"{base}_{k}"
    return name


def via_name(rc, n_layers):
    """A class's via padstack: Via[0-n]_<D>:<d>_um in whole micrometres (Freerouting drops a
    decimal fraction from via names, KiCad reads the drill from the name)."""
    return f"Via[0-{n_layers - 1}]_{round(rc.via[0] * 1000)}:{round(rc.via[1] * 1000)}_um"


# ----------------------------------------------------------------------------- pads
def _poly(rings):
    if not rings or len(rings[0]) < 3:
        return None
    g = Polygon(rings[0], [h for h in rings[1:] if len(h) >= 3])
    return g if g.is_valid else g.buffer(0)


def pad_join(a, b, curved):
    """KiCad includes a shared edge between polygonal pads. With a
    rounded land it requires interior overlap, even along a straight
    edge of a roundrect. The bridge supplies conn_by_layer on layers
    whose arc approximation changes between inside and outside.
    """
    return a.relate_pattern(b, "T********") if curved else a.intersects(b)


def _pad_shapes(pad):
    """(dsn shape, {layer: real copper}) as shapely geometry. KiCad's DSN pin carries one
    shape for all layers (the pad's ALL_LAYERS shape, first outline of a custom pad)."""
    real = {}
    if "poly" in pad:
        g = unary_union([x for x in (_poly(r) for r in pad["poly"]) if x is not None])
        for l in pad["layers"]:
            real[l] = g
        first = _poly(pad["poly"][0]) if pad["poly"] else None
    else:
        byl = pad.get("poly_by_layer") or {}
        for l, polys in byl.items():
            real[l] = unary_union([x for x in (_poly(r) for r in polys) if x is not None])
        f = byl.get(pad["layers"][0]) if pad["layers"] else None
        first = _poly(f[0]) if f else None
    return first, real


def _excess(real, dsn):
    """How far `real` copper reaches beyond the `dsn` shape (directed Hausdorff, mm)."""
    if real is None or dsn is None or real.is_empty:
        return 0.0
    out = real.difference(dsn.buffer(1e-6))
    if out.is_empty or out.area < 1e-10:
        return 0.0
    pts = shapely.get_coordinates(shapely.segmentize(out.boundary, 0.01))
    return max(float(dsn.distance(Point(x, y))) for x, y in pts) if len(pts) else 0.0


def _ring(pad, dsn):
    """Smallest distance from the pad's hole edge to the DSN shape's boundary (negative when
    the hole is not inside the shape)."""
    h = pad.get("hole")
    if not h or dsn is None:
        return None
    seg = LineString([h["a"], h["b"]]) if h["a"] != h["b"] else Point(h["a"])
    return float(dsn.exterior.distance(seg)) - h["width"] / 2 if dsn.contains(seg) else -h["width"] / 2


def _pad_requirements(info, rb, p, pad, sev, outside=False):
    """{(routing class, layer): clearance mm} for one pad (see module docstring). `outside`: the
    DSN pin is the pad's own copper (pad_shapes "outside", translate.circumscribe_pins), so the
    clearance needs no allowance for chords inside the outline (applied on every side, that
    allowance closed the one legal escape between 0.4 mm-pitch pads 0.2 mm apart at 0.2 mm
    clearance: kata0510 rp2040, qubik bmps)."""
    s = info["settings"]
    cu = p.copper
    pi = pad_item(info, pad)
    dsn, real = _pad_shapes(pad)
    ring = _ring(pad, dsn)
    mask_on = not _severity_ignored(sev, "solder_mask_bridge") and not pad.get("allow_bridges")
    out = {}
    own = pad.get("net") or ""
    for n, rc in p.classes.items():
        if not rc.rep:
            continue
        # the class's tracks that need the clearance are other nets': a representative on the
        # pad's own net reads net-conditional rules wrongly ("A.Net != B.Net" never holds; on
        # oasis C2's +18V pad got the class's 0.15 mm instead of the custom rule's 0.2 mm,
        # and Freerouting routed 30 um inside it)
        rep = rc.rep if rc.rep != own else next((x for x in rc.nets if x and x != own), rc.rep)
        D, d = rc.via
        rv = (D - d) / 2
        for l in cu:
            if l not in pad["layers"]:
                continue
            e = 0.0 if outside else _excess(real.get(l), dsn)
            t = net_item(info, rep, "track", l, rc.widths[l])
            v = net_item(info, rep, "via", l)
            tw = _strict_min(rb, "clearance", pi, t, l) + e
            vw = _strict_min(rb, "clearance", pi, v, l) + e
            if pad.get("hole"):
                hc_t = _strict_min(rb, "hole_clearance", pi, t, l)
                hc_v = _strict_min(rb, "hole_clearance", pi, v, l)
                if ring is not None:
                    tw = max(tw, hc_t - ring)
                    vw = max(vw, hc_v - ring)
                if pad.get("drilled") and ring is not None:
                    vw = max(vw, _strict_min(rb, "hole_to_hole", pi, v, None) - rv - ring)
            vw = max(vw, _strict_min(rb, "hole_clearance", v, pi, l) - rv + e)
            side = "F" if l == cu[0] else ("B" if l == cu[-1] else None)
            if mask_on and side and side in (pad.get("mask") or {}):
                m = pad["mask"][side] + s.get("mask_to_copper", 0.0) + e
                tw = max(tw, m)
                tented = s.get("tent_vias_front" if side == "F" else "tent_vias_back", True)
                vw = max(vw, m if tented else m + s.get("mask_min_web", 0.0) + s.get("mask_expansion", 0.0))
            if pad.get("attr") == "npth" and pad.get("hole") and pad["hole"]["a"] != pad["hole"]["b"]:
                ec_t = _strict_min(rb, "edge_clearance", t, EDGE_ITEM, l)
                ec_v = _strict_min(rb, "edge_clearance", v, EDGE_ITEM, l)
                tw, vw = max(tw, ec_t + e), max(vw, ec_v + e)
            out[(n, l)] = (up(max(tw, EPS_SHORT)), up(max(vw, EPS_SHORT)))
    return out


# ----------------------------------------------------------------------------- obstacles
def _obstacle_class(p, prefix, vec):
    for name, oc in p.obstacle_classes.items():
        if name.startswith(prefix) and oc.values == vec:
            return name
    name = f"{prefix}{sum(1 for k in p.obstacle_classes if k.startswith(prefix))}"
    p.obstacle_classes[name] = ObstacleClass(name, dict(vec))
    return name


def _zero_class(p):
    name = "haslam_zero"
    if name not in p.obstacle_classes:
        p.obstacle_classes[name] = ObstacleClass(name, {(n, l): (0.0, 0.0) for n in p.classes for l in p.copper})
    return name


def _edge_geoms(info):
    """(cut-outs and stray edge geometry as polygons, board region). Edges are Edge.Cuts
    shapes at zero width (board and footprint) and Margin shapes at their stroke width."""
    board = None
    rings = info.get("outline") or []
    polys = [x for x in (_poly(r) for r in rings) if x is not None]
    if polys:
        board = unary_union(polys)
    cut = []
    for pg in polys:
        for h in pg.interiors:
            hp = Polygon(h)
            if hp.area > 1e-8:
                cut.append(hp)
    stray = []
    bnd = board.boundary if board is not None else None
    for e in info.get("edges") or []:
        g = _edge_line(e)
        if g is None or g.is_empty or g.length <= 1e-9:
            continue  # zero-length edge shapes (gitberthe, keebio, neotron): nothing to keep out,
                      # and shapely.segmentize raises on them
        w = e.get("width", 0.0) if e.get("layer") == "Margin" else 0.0
        if e.get("layer") == "Edge.Cuts" and bnd is not None:
            pts = shapely.get_coordinates(shapely.segmentize(g, 0.05))
            if all(bnd.distance(Point(x, y)) < 0.002 for x, y in pts):
                continue  # part of the outline: Freerouting's boundary or a cut-out
        stray.append(g.buffer(max(w / 2, 0.0005), quad_segs=8))
    return cut, stray, board


def _outside(board):
    """The region outside the board's outer outline as hole-free polygons: a frame as wide as the
    board on every side (Freerouting routes only within its items' box, which overhanging parts
    widen by far less), split at the board's centre so no piece holds the board as a window.
    Freerouting reads the outline as a line kept clear on both sides and routed copper beyond it
    (atlantis can485: 12 mm of track 0.26 mm outside the board edge)."""
    if board is None or board.is_empty:
        return []
    shell = unary_union([Polygon(pg.exterior) for pg in getattr(board, "geoms", [board])])
    x0, y0, x1, y1 = shell.bounds
    m = max(x1 - x0, y1 - y0)
    frame = box(x0 - m, y0 - m, x1 + m, y1 + m).difference(shell)
    cx = (x0 + x1) / 2
    out = []
    for half in (box(x0 - m, y0 - m, cx, y1 + m), box(cx, y0 - m, x1 + m, y1 + m)):
        g = frame.intersection(half)
        out += [x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon" and x.area > 1e-8]
    return out


def _edge_line(e):
    k = e.get("kind")
    if k == "segment":
        return LineString(e["pts"])
    if k == "arc":
        from haslam.board.geom import arc_points
        return LineString(arc_points(tuple(e["pts"][0]), tuple(e["pts"][1]), tuple(e["pts"][2]), 0.001))
    if k == "circle":
        return Point(e["center"]).buffer(e["radius"], quad_segs=64).exterior
    if k == "rect":
        (x1, y1), (x2, y2) = e["pts"]
        return box(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)).exterior
    if k == "poly":
        gs = [x for x in (_poly(r) for r in e.get("rings") or []) if x is not None]
        return unary_union([g.boundary for g in gs]) if gs else None
    if k == "polyline" and len(e.get("pts") or []) >= 2:
        return LineString(e["pts"])
    return None


def _obstacles(info, rb, p, sev, opts):
    cu = p.copper
    # ---- edges: Freerouting's outline and the edge class carry the track requirement; where
    # vias need more (KiCad's board setup often asks more of vias than a custom track rule),
    # a via keepout band of the difference lines every edge
    vec, band = {}, 0.0
    for n, rc in p.classes.items():
        if not rc.rep:
            continue
        for l in cu:
            t = net_item(info, rc.rep, "track", l, rc.widths[l])
            v = net_item(info, rc.rep, "via", l)
            ew = _strict_min(rb, "edge_clearance", t, EDGE_ITEM, l)
            ev_ = _strict_min(rb, "edge_clearance", v, EDGE_ITEM, l)
            vec[(n, l)] = (up(max(ew, 0.0)), up(max(ev_, 0.0)))
            band = max(band, ev_)
    p.obstacle_classes["haslam_edge"] = ObstacleClass("haslam_edge", vec)
    track_edge = max(v[0] for v in vec.values()) if vec else 0.0
    cut, stray, board = _edge_geoms(info)
    for g in cut:
        p.obstacles.append(Obstacle("keepout", "signal", g, "haslam_edge", "board cut-out"))
    for g in stray:
        p.obstacles.append(Obstacle("keepout", "signal", g, "haslam_edge", "edge shape"))
    for g in _outside(board):
        p.obstacles.append(Obstacle("keepout", "signal", g, "haslam_edge", "outside the outline", outline=True))
    p.notes["via_edge_band"] = round(band, 4)
    if band > track_edge + 1e-6 and board is not None and not opts.get("no_band"):
        # Freerouting's outline has one clearance for tracks and vias: a band inside the
        # outer outline keeps vias at their own distance (cut-outs and stray edges carry
        # both values in their class)
        w = up(band)
        shell = unary_union([Polygon(pg.exterior) for pg in getattr(board, "geoms", [board])])
        inner = shell.buffer(-w, quad_segs=16)
        geo = shell.difference(inner) if not inner.is_empty else shell
        if not geo.is_empty:
            p.obstacles.append(Obstacle("via_keepout", "signal", geo, _zero_class(p), "via edge band"))
    # ---- NPTH round holes (KiCad exports them as round keepouts at hole + board hole clearance)
    for pad in info["pads"]:
        h = pad.get("hole")
        if not h:
            continue
        slot = h["a"] != h["b"]
        if not pad.get("round_keepout"):
            if pad.get("layers"):
                continue    # a DSN pin with copper: its pin class holds the hole (_pad_requirements)
            # a hole without copper that is no round keepout (an NPTH slot whose drill fills its
            # pad): KiCad exports it as a pin without copper, which no pin class covers, so it
            # was no obstacle at all (kbx81 climatesprinklercontroller: tracks 0.1 mm from LED
            # pegs' slots, hole and edge clearance errors)
        pi = pad_item(info, pad)
        vec = {}
        for n, rc in p.classes.items():
            if not rc.rep:
                continue
            D, d = rc.via
            for l in cu:
                t = net_item(info, rc.rep, "track", l, rc.widths[l])
                v = net_item(info, rc.rep, "via", l)
                tw = _strict_min(rb, "hole_clearance", pi, t, l)
                vw = max(_strict_min(rb, "hole_clearance", pi, v, l),
                         _strict_min(rb, "hole_to_hole", pi, v, None) + d / 2 - D / 2)
                if pad.get("attr") != "npth":
                    tw = max(tw, _strict_min(rb, "clearance", pi, t, l))
                    vw = max(vw, _strict_min(rb, "clearance", pi, v, l))
                elif slot:
                    # KiCad's DRC tests an NPTH slot's wall as a board edge (as in _pad_requirements)
                    tw = max(tw, _strict_min(rb, "edge_clearance", t, EDGE_ITEM, l))
                    vw = max(vw, _strict_min(rb, "edge_clearance", v, EDGE_ITEM, l))
                vec[(n, l)] = (up(max(tw, EPS_SHORT)), up(max(vw, EPS_SHORT)))
        cls = _obstacle_class(p, "haslam_hole", vec)
        geo = (LineString([h["a"], h["b"]]).buffer(h["width"] / 2, quad_segs=16) if slot
               else ("circle", h["a"][0], h["a"][1], h["width"]))
        p.obstacles.append(Obstacle("keepout", "signal", geo, cls, f"hole {pad['ref']}.{pad['number']}"))
    # ---- copper graphics and texts (no net: shorts; with a net: foreign copper)
    for g in info.get("graphics") or []:
        gi = graphic_item(info, g)
        vec = {}
        for n, rc in p.classes.items():
            if not rc.rep:
                continue
            for l in cu:
                if l not in g["layers"]:
                    continue
                t = net_item(info, rc.rep, "track", l, rc.widths[l])
                v = net_item(info, rc.rep, "via", l)
                tw = _strict_min(rb, "clearance", gi, t, l)
                vw = _strict_min(rb, "clearance", gi, v, l)
                vec[(n, l)] = (up(max(tw, EPS_SHORT)), up(max(vw, EPS_SHORT)))
        if not vec:
            continue
        cls = _obstacle_class(p, "haslam_cu", vec)
        why = f"copper {g.get('cls')} {g.get('owner') or 'board'} {g.get('net') or 'no net'}"
        shapes = {}
        for l, polys in g["layers"].items():
            geo = unary_union([x for x in (_poly(r) for r in polys) if x is not None])
            if not geo.is_empty:
                shapes[l] = geo
        net = g.get("net") or ""
        if net in p.net_class and shapes and all(isinstance(s, Polygon) and len(s.interiors) == 0
                                                 for s in shapes.values()):
            # copper of a net: a pin of that net in the DSN (a connection target for its
            # own net, an obstacle in class `cls` for the others)
            p.net_graphics.append((net, shapes, cls, why))
            continue
        for l, geo in shapes.items():
            p.obstacles.append(Obstacle("keepout", l, geo, cls, why))
    # ---- haslam.route.critical's pours: hard obstacles for the other nets
    for z in opts.get("crit_zones") or []:
        net = z.get("net") or ""
        if net not in p.net_class:
            continue
        nc = info["nets"].get(net, {}).get("netclass", "Default")
        zi = dict(type="Zone", net=net, netclass=nc, constituents=nc.split(","), copper=True,
                  connected=True, layers=list(z.get("layers") or []))
        zc = z.get("clearance") or 0.0
        vec = {}
        for n, rc in p.classes.items():
            if not rc.rep:
                continue
            ring = (rc.via[0] - rc.via[1]) / 2
            for l in cu:
                t = net_item(info, rc.rep, "track", l, rc.widths[l])
                v = net_item(info, rc.rep, "via", l)
                tw = max(zc, _strict_min(rb, "clearance", zi, t, l))
                vw = max(zc, _strict_min(rb, "clearance", zi, v, l), _strict_min(rb, "hole_clearance", zi, v, l) - ring)
                web = z.get("reserved_web", 0.0)
                tw += web
                vw += web
                vec[(n, l)] = (up(max(tw, EPS_SHORT)), up(max(vw, EPS_SHORT)))
        cls = _obstacle_class(p, "haslam_crit", vec)
        port = (opts.get("stage_ports") or {}).get(z.get("name"))   # opt-in (haslam.stage.integrate, PST9)
        for l, polys in (z.get("layers") or {}).items():
            for rings in polys:
                g = _poly(rings)
                if g is not None and port is not None:
                    # a stage port: the zone is a pin of its net only inside the port window; the rest of it is a
                    # keep-out for every net, its own included, so the net's feed reaches the stage there
                    for q in getattr(g.difference(port), "geoms", [g.difference(port)]):
                        for k in _hole_free(q):
                            p.obstacles.append(Obstacle("keepout", l, k, cls, f"stage port {z.get('name')} {net}"))
                    g = g.intersection(port)
                    parts = [k for q in getattr(g, "geoms", [g]) for k in _hole_free(q)]
                else:
                    parts = _hole_free(g) if g is not None else []
                for part in parts:
                    p.net_graphics.append((net, {l: part}, cls, f"zone {z.get('name')} {net}"))
    # ---- rule areas: KiCad's disallow test is plain intersection
    for z in info.get("zones") or []:
        if not z.get("rule_area") or not (z.get("no_tracks") or z.get("no_vias")):
            continue
        geo = unary_union([x for x in (_poly(r) for r in z["rings"]) if x is not None])
        if geo.is_empty:
            continue
        # no tracks but vias allowed (e.g. a board's unused layer: a full-layer area): a through via
        # passes, as KiCad's disallow test does; a plain keepout would stop every via on the board
        kind = ("keepout" if z.get("no_vias") else "wire_keepout") if z.get("no_tracks") else "via_keepout"
        zc = _zero_class(p)
        for l in z["layers"]:
            p.obstacles.append(Obstacle(kind, l, geo, zc, f"rule area {z.get('name') or ''} {z.get('owner') or ''}"))
    # ---- thermal-spoke corridors: for the pads named in opts["thermal_pads"] (pad uuids;
    # the repair loop adds the pads KiCad reports starved), or for all pads with "all"
    pads = opts.get("thermal_pads")
    if pads:
        for geo, layer, pad in thermal_corridors(info, p, None if pads == "all" else set(pads), sev):
            p.obstacles.append(Obstacle("keepout", layer, geo, _zero_class(p),
                                        f"thermal spokes {pad['ref']}.{pad['number']}"))


def _mask_openings(info, p, sev, pad_vec, outside=False):
    """Keepouts for the solder-mask openings drawn as
    graphics (board and footprint shapes and texts on F.Mask/B.Mask).

    KiCad's DRC (drc_test_provider_solder_mask.cpp) counts a bridge whenever one such
    opening exposes copper of two nets on its outer layer (within the mask-to-copper
    clearance); no-net copper never bridges, and openings in footprints that allow
    bridges are skipped. So the router's copper of a net must stay out of an opening that
    exposes another net's copper, and of an empty one altogether. An opening becomes a
    keepout (class haslam_mask: mask-to-copper clearance), minus a hole round every netted pad
    it exposes, so the pad's net can still reach it: the hole is as large as the pad's own
    clearance (other nets keep that far away anyway). An opening that shuts a pad in (no gap
    a track of its net fits through on the hole's rim: a solder jumper's, a crystal's) is left
    out, as before (raising the pad's clearance over its share of the opening walled
    protocentral pulse-express in: 5 -> 12-13 open).

    Before, any opening that touched a pad was left out entirely: a fiducial's mask ring
    touching its no-net dot let other nets' tracks through it (adafruit fona: HP+ under FID1),
    a text over a jumper's corner did too (lenaschimmel bestelampe 'Lampe': one track, 36-42
    bridges)."""
    if _severity_ignored(sev, "solder_mask_bridge") or not info.get("mask_openings"):
        return []
    cu = p.copper
    m2c = info["settings"].get("mask_to_copper", 0.0)
    side_layer = {"F.Mask": cu[0], "B.Mask": cu[-1]}
    allow = {pad.get("comp") for pad in info["pads"] if pad.get("allow_bridges")}
    exposed = {}  # layer -> [(pad index, real copper, clearance of other nets from it, own track width)]
    for i, vec in pad_vec.items():
        pad = info["pads"][i]
        net = pad.get("net") or ""
        if not net:
            continue
        dsn, real = _pad_shapes(pad)
        for l in (cu[0], cu[-1]):
            g = real.get(l)
            if g is None or g.is_empty or l not in pad["layers"]:
                continue
            e = 0.0 if outside else _excess(g, dsn)
            r = min(min(v) for (n, ll), v in vec.items() if ll == l) - e if any(ll == l for _, ll in vec) else 0.0
            rc = p.classes.get(p.net_class.get(net))
            w = rc.widths[l] if rc else 0.0
            exposed.setdefault(l, []).append((i, g, max(r, 0.0), w))
    trees = {l: shapely.STRtree([g for _, g, _, _ in v]) for l, v in exposed.items()}
    vec = {(n, l2): (up(max(m2c, EPS_SHORT)), up(max(m2c, EPS_SHORT))) for n in p.classes for l2 in cu}
    obs = []
    for m in info["mask_openings"]:
        l = side_layer.get(m.get("layer"))
        if l is None or (m.get("owner") and m["owner"] in allow):
            continue
        geo = unary_union([x for x in (_poly(r) for r in m.get("polys") or []) if x is not None])
        if geo.is_empty:
            continue
        reach_geo = geo.buffer(m2c) if m2c > 0 else geo
        hits = []
        if l in trees:
            for k in trees[l].query(reach_geo):
                i, g, r, w = exposed[l][int(k)]
                if g.intersects(reach_geo):
                    hits.append((i, g, r, w))
        keep = geo
        shut = False
        for i, g, r, w in hits:
            hole = g.buffer(r, quad_segs=8)
            if hole.exterior.difference(geo.buffer(m2c + 1e-4)).length < max(w, 1e-3):
                shut = True   # a pad the opening shuts in (a jumper's, a crystal's): left as before
                break
            keep = keep.difference(hole)
        nets = sorted({info["pads"][j].get("net") or "" for j, _, _, _ in hits})
        if shut or len(nets) > 1:
            # KiCad counts a bridge for any copper of a net in an opening that exposes another
            # net's: the holes let a pad's own net in (the router joins a jumper's pads at the
            # price of bridges, jkiv cm4-carrier JP1-JP4); haslam.route.blocked holds it exactly
            p.bridging_openings.append((l, reach_geo, f"mask opening {m.get('cls')} {m.get('owner') or 'board'}", nets))
        if shut or keep.is_empty or keep.area < 1e-6:
            continue
        obs.append(Obstacle("keepout", l, keep, _obstacle_class(p, "haslam_mask", vec),
                            f"mask opening {m.get('cls')} {m.get('owner') or 'board'}"
                            + (f" (around {len(hits)} pads)" if hits else "")))
    return obs


def _hole_free(g):
    """Simple polygons that together cover polygon `g`: each hole is cut open by a vertical
    line through it (a DSN pin shape has no holes)."""
    from shapely.ops import split
    out, todo = [], [g]
    while todo:
        q = todo.pop()
        if not isinstance(q, Polygon) or q.is_empty or q.area < 1e-9:
            continue
        if not q.interiors:
            out.append(q)
            continue
        x = Polygon(q.interiors[0]).representative_point().x
        _, y0, _, y1 = q.bounds
        pieces = [x_ for x_ in split(q, LineString([(x, y0 - 1), (x, y1 + 1)])).geoms]
        if len(pieces) < 2:
            out.append(Polygon(q.exterior))
            continue
        todo.extend(pieces)
    return out


def thermal_corridors(info, p, pad_uuids=None, sev=None, solid=False):
    """[(geometry, layer, pad)]: strips to keep foreign copper out of so that KiCad's zone
    filler can draw enough thermal spokes for a pad that connects to a zone of its net with
    thermal relief (starved_thermal; a pad whose spokes are all cut is also left unconnected).

    A spoke runs from the pad along one of four directions (the pad's spoke angle + k*90)
    and must land in zone fill past the thermal gap. Fill can only exist inside the zone,
    away from foreign pads and copper by the zone clearance and from the board edge; so each
    strip (spoke width + 2 clearances wide, reaching past the gap by the zone's minimum width)
    is cut to that potential fill, and only the `min_resolved_spokes` strips with the most
    landing area are kept. `pad_uuids` limits the pads (None: all).

    A strip gives way where it would block another pin's only escape (gives_way): strips that
    block none are preferred; when fewer than `min_resolved_spokes` of those are left and the
    pad has a way out for a track itself, the pad gets no strips at all. Its zone then reaches
    it through the routing or not at all (has_way): KiCad reports no starved thermal for a pad with no
    spoke that a track joins to its net (checked with kicad-cli on a pad with every spoke cut),
    and a lone spoke would be one (actual 1 < 2). bancouver40 dogema48: with a 0.508 mm zone
    clearance, the strips of a 0.5 mm-pitch QFN's GND pins closed their neighbours' only
    escapes, every seed; the human's GND pins there have no spokes and no error.

    `solid`: the pads that connect to their zone solidly instead (pour_links): the zone's fill
    must still touch them, so one strip as wide as the pad, from the pad's edge to the zone's
    minimum width of fill past the clearance, along the axis with the most fill (giacobot: a
    cell's +BATT, +3V3 and GND copper beside U2's LX pins cut the small solid LX pours off
    both pins, so the switch node lost its pour and LX was left unconnected)."""
    if not solid and sev and _severity_ignored(sev, "starved_thermal"):
        return []
    s = info["settings"]
    need = 1 if solid else int(s.get("min_resolved_spokes") or 2)
    zones = [z for z in info.get("zones") or [] if not z.get("rule_area") and z.get("net") and not z.get("teardrop")]
    out = []
    if not zones or need <= 0:
        return out
    board = None
    rings = info.get("outline") or []
    polys = [x for x in (_poly(r) for r in rings) if x is not None]
    if polys:
        board = unary_union(polys)
    foreign_cache = {}
    zone_geo, fill_cache = {}, {}   # per zone: its polygon; per (zone, layer, net, clearance): its potential fill
    lane_w = max(s.get("min_track") or 0.0, 0.1)
    by_layer = {}

    def pads_on(layer):
        """(STRtree, [(pad, copper)]) of every pad with copper on `layer`."""
        if layer not in by_layer:
            items = []
            for q in info["pads"]:
                g = _pad_shapes(q)[1].get(layer)
                if g is not None and not g.is_empty:
                    items.append((q, g))
            by_layer[layer] = (shapely.STRtree([g for _, g in items]), items)
        return by_layer[layer]

    def free_lanes(q, g, layer):
        """Straight ways out of pad q (copper g) for a track of the board's minimum width along
        its own axes that cross no other pad: where a track from it can go."""
        tree, items = pads_on(layer)
        cx, cy = q["pos"]
        x0, y0, x1, y1 = g.bounds
        far = max(x1 - cx, cx - x0, y1 - cy, cy - y0) + 1.0
        out = []
        for k in range(4):
            a = math.radians((q.get("orient") or 0.0) + 90 * k)
            lane = LineString([(cx, cy), (cx + far * math.cos(a), cy - far * math.sin(a))]).buffer(
                lane_w / 2, cap_style="flat")
            if board is not None and not board.contains(lane):
                continue
            hit = False
            for i in tree.query(lane):
                o, og = items[int(i)]
                if o is not q and o.get("net") != q.get("net") and og.intersects(lane):
                    hit = True
                    break
            if not hit:
                out.append(lane.difference(g))
        return out

    def has_way(q, g, layer):
        """Whether a track can leave pad q (copper g): a free lane, or a short straight piece to
        another pad of its net that crosses no other net's pad (a QFN's exposed pad to its GND pins)."""
        if free_lanes(q, g, layer):
            return True
        from shapely.ops import nearest_points
        tree, items = pads_on(layer)
        for i in tree.query(g.buffer(2.0)):
            o, og = items[int(i)]
            if o is q or o.get("net") != q.get("net"):
                continue
            a, b2 = nearest_points(g, og)
            piece = LineString([a, b2]).buffer(lane_w / 2) if a.distance(b2) > 1e-6 else None
            if piece is None or not any(oo.get("net") != q.get("net") and oog.intersects(piece)
                                        for oo, oog in (items[int(j)] for j in tree.query(piece))):
                return True
        return False

    def gives_way(strip, pad, layer):
        """Whether `strip` (the pad's strips together) covers every free lane of some other pin
        (another net's pad next to it)."""
        tree, items = pads_on(layer)
        for i in tree.query(strip.buffer(lane_w)):
            q, g = items[int(i)]
            if q is pad or q.get("net") == pad.get("net") or not q.get("net"):
                continue
            lanes = free_lanes(q, g, layer)
            if lanes and all(strip.intersection(x).area > 1e-6 for x in lanes):
                return True
        return False

    def foreign(layer, net, clr):
        key = (layer, net, round(clr, 4))
        if key not in foreign_cache:
            geos = []
            for q in info["pads"]:
                if q.get("net") == net and net:
                    continue
                _, rq = _pad_shapes(q)
                g = rq.get(layer)
                if g is not None and not g.is_empty:
                    geos.append(g.buffer(clr, quad_segs=4))
                h = q.get("hole")
                if h and not rq.get(layer):
                    geos.append(LineString([h["a"], h["b"]]).buffer(h["width"] / 2 + clr) if h["a"] != h["b"]
                                else Point(h["a"]).buffer(h["width"] / 2 + clr))
            for g in info.get("graphics") or []:
                if g.get("net") == net and net:
                    continue
                for r in (g.get("layers") or {}).get(layer, []):
                    pg = _poly(r)
                    if pg is not None:
                        geos.append(pg.buffer(clr, quad_segs=4))
            foreign_cache[key] = unary_union(geos) if geos else Polygon()
        return foreign_cache[key]

    for pad in info["pads"]:
        if not pad.get("net") or not pad.get("layers"):
            continue
        if pad_uuids is not None and pad.get("uuid") not in pad_uuids:
            continue
        dsn, real = _pad_shapes(pad)
        for z in zones:
            if z["net"] != pad["net"]:
                continue
            conn = pad.get("zone_connection") or "inherited"
            if conn == "inherited":
                conn = z.get("pad_connection") or "thermal"
            if conn == "thru_hole_only":
                conn = "thermal" if pad.get("attr") == "pth" else "full"
            if conn != ("full" if solid else "thermal"):
                continue
            zk = id(z)
            if zk not in zone_geo:
                zone_geo[zk] = unary_union([x for x in (_poly(r) for r in z["rings"]) if x is not None])
            zg = zone_geo[zk]
            for l in pad["layers"]:
                if l not in z["layers"]:
                    continue
                cop = real.get(l)
                if cop is None or cop.is_empty or not zg.intersects(cop):
                    continue
                gap = 0.0 if solid else (pad.get("thermal_gap") or z.get("thermal_gap") or 0.5)
                mt = z.get("min_thickness") or 0.0
                # KiCad draws no spoke wider than the pad (kata0510 rp2040: the human's GND pin
                # U2.19, 0.2 mm wide between 0.4 mm-pitch neighbours that both escape straight
                # out, has its spokes with the zone's 0.508 mm spoke width; a strip that wide
                # closed both neighbours' only escapes)
                rr = cop.minimum_rotated_rectangle
                rc = list(rr.exterior.coords) if rr.geom_type == "Polygon" else []
                pmin = min(math.dist(rc[0], rc[1]), math.dist(rc[1], rc[2])) if len(rc) >= 3 else None
                sw = pad.get("spoke_width") or z.get("spoke_width") or 0.5
                if solid and pmin:
                    sw = pmin       # solid fill meets the pad across its whole width
                if pmin:
                    sw = min(sw, pmin)
                sw = max(sw, mt)
                clr = max(z.get("clearance") or 0.0, s.get("min_clearance", 0.0))
                fk = (zk, l, pad["net"], clr)
                if fk not in fill_cache:   # the same for every pad of this zone, net and layer
                    fill = zg
                    if board is not None:
                        fill = fill.intersection(board.buffer(-s.get("edge_clearance", 0.0)))
                    fill_cache[fk] = fill.difference(foreign(l, pad["net"], clr))
                fill = fill_cache[fk]
                if fill.is_empty:
                    continue
                cx, cy = pad["pos"]
                minx, miny, maxx, maxy = cop.bounds
                half = max(maxx - cx, cx - minx, maxy - cy, cy - miny)
                reach = half + gap + max(mt, 0.1) + clr
                ring = cop.buffer(gap, quad_segs=8)
                fill_ring = []      # fill.union(ring) and cop.buffer(1e-4): once per pad, not per strip
                cand = []
                for k in range(4):
                    # KiCad lays the spokes out in the pad's frame: the spoke angle is relative to the
                    # pad's orientation (bancouver40: a 45-degree QFN's GND pins U1.15 and U1.23 got
                    # axis-aligned corridors across their neighbours' only escapes, every seed)
                    a = math.radians((pad.get("spoke_angle") or 0.0) + (pad.get("orient") or 0.0) + 90 * k)
                    ex, ey = cx + reach * math.cos(a), cy - reach * math.sin(a)
                    strip = LineString([(cx, cy), (ex, ey)]).buffer(sw / 2 + clr, cap_style="flat")
                    # fill the spoke can reach: pieces of the strip's fill that enter the relief gap
                    # (beyond a foreign pad in its way, fill is no landing: KiCad's spoke stops there)
                    sf = strip.intersection(fill)
                    land = unary_union([q for q in getattr(sf, "geoms", [sf]) if q.intersects(ring)] or [Polygon()])
                    land = land.difference(ring)
                    if land.area < sw * max(mt, 0.05):
                        continue
                    if not fill_ring:
                        fill_ring[:] = [fill.union(ring), cop.buffer(1e-4)]
                    cand.append((land.area, strip.intersection(fill_ring[0]).difference(fill_ring[1])))
                cand.sort(key=lambda t: -t[0])
                clear = []    # the best strips that, together, leave every neighbour a way out
                for c in cand:
                    if len(clear) < need and not gives_way(unary_union([g for _, g in clear] + [c[1]]), pad, l):
                        clear.append(c)
                if len(clear) < min(need, len(cand)) and has_way(pad, cop, l):
                    continue      # strips that close a neighbour in: none, the pad joins its net by a track
                if len(clear) >= min(need, len(cand)):
                    cand = clear
                corridor = unary_union([g for _, g in cand[:need]]) if cand else None
                if corridor is not None and not corridor.is_empty:
                    out.append((corridor, l, pad))
    return out


def _class_of(info, net):
    """(clearance, track width) of `net`'s netclass (Default when unknown), at least the board minima."""
    s = info.get("settings") or {}
    ncs = info.get("netclasses") or {}
    nc = ncs.get(((info.get("nets") or {}).get(net) or {}).get("netclass") or "Default") or ncs.get("Default") or {}
    return (max(float(nc.get("clearance") or 0.0), float(s.get("min_clearance") or 0.0), 0.1),
            max(float(nc.get("track_width") or 0.0), float(s.get("min_track") or 0.0), 0.1))


def escape_lanes(info, p=None, reach=1.5):
    """[(geometry, layer, pad)]: lanes to keep other nets out of so that a pad that does not touch its
    own net's copper keeps its short way there (pour_links, the hot-loop cells stage).

    For each pad with a net, on each of its copper layers: when no zone of its net covers the pad
    there, the shortest straight piece from the pad to the nearest zone of its net on that layer (the
    zone within `reach` mm), to where that zone can pour at its minimum width (its pourable core: the
    outline less other nets' pads at its clearance, shrunk by half that width), if it crosses no other
    net's pad, widened to the net's track width plus its clearance each side and run on into the core. open-authenticator: U4's
    L1 pins (U4.2, U4.4) sit 0.2-0.55 mm below their own L1 zones and join them by short tracks; the
    cell's GND via between the pins and the zone corners took that gap and both pins were left
    unconnected. Lanes to the nearest other pad of the net are not laid: on ericmullally's power
    supply they left IC1's cells only paths that walled in PG and Vaux (both cells reverted by the
    reachability backstop, which catches a pin cut off from its pads without them)."""
    from shapely.ops import nearest_points
    zones = [z for z in info.get("zones") or [] if not z.get("rule_area") and z.get("net") and not z.get("teardrop")]
    zgeo = {}
    for z in zones:
        g = unary_union([x for x in (_poly(r) for r in z["rings"]) if x is not None] or [Polygon()])
        for l in z.get("layers") or []:
            zgeo.setdefault((z["net"], l), []).append((g, float(z.get("min_thickness") or 0.0),
                                                       float(z.get("clearance") or 0.0)))
    by_layer = {}
    for q in info.get("pads") or []:
        for l, g in (_pad_shapes(q)[1] or {}).items():
            if g is not None and not g.is_empty:
                by_layer.setdefault(l, []).append((q, g))
    trees = {l: (shapely.STRtree([g for _, g in v]), v) for l, v in by_layer.items()}
    cores = {}

    def core(zg, mt, zclr, net, l):
        """Where the zone's fill can run at its minimum width: its outline less other nets' pads at the zone's
        clearance, shrunk by half that width (the centres of every mt-wide strip of fill it can pour)."""
        k = (id(zg), l)
        if k not in cores:
            tree, items = trees.get(l, (None, []))
            foreign = [g.buffer(zclr) for q, g in (items[int(i)] for i in (tree.query(zg) if tree is not None else []))
                       if q.get("net") != net] if items else []
            room = zg.difference(unary_union(foreign)) if foreign else zg
            cores[k] = room.buffer(-max(mt, 0.05) / 2)
        return cores[k]
    out = []
    for l, (tree, items) in trees.items():
        for pad, cop in items:
            net = pad.get("net")
            if not net:
                continue
            own_z = zgeo.get((net, l)) or []
            if any(zg.intersects(cop) for zg, _, _ in own_z):
                continue          # touches its zone: a solid or thermal link (thermal_corridors)
            clr, w = _class_of(info, net)
            best = None
            for zg, mt, zclr in own_z:
                if zg.is_empty or cop.distance(zg) > reach:
                    continue
                # aimed at the zone's pourable core, not its outline: open-authenticator's U4.2 aimed at its
                # L1-Pad2 zone's corner, a wedge the cell's +3V3 hop then left too thin to pour
                c = core(zg, mt, zclr, net, l)
                if c.is_empty:
                    continue
                d = cop.distance(c)
                if d <= reach + max(mt, 0.05) and (best is None or d < best[0]):
                    best = (d, c, mt, zg, zclr)
            if best is None or best[0] <= 1e-6:
                continue
            a, b = nearest_points(cop, best[1])
            dx, dy = b.x - a.x, b.y - a.y
            n = math.hypot(dx, dy) or 1.0
            ext = max(best[2] / 2, w / 2)        # on into the core by half the fill's width
            line = LineString([(a.x, a.y), (b.x + dx / n * ext, b.y + dy / n * ext)])
            lane = line.buffer(w / 2 + clr, cap_style="flat")
            # and a landing where the lane meets the zone: room for the fill to pour its minimum width round the
            # track's end past the zone's clearance, so the other nets' copper beside the lane cannot thin it away
            end = Point(line.coords[-1])
            lane = lane.union(end.buffer(max(best[2], 0.05) + best[4]).intersection(best[3]))
            hit = False
            for i in tree.query(line.buffer(w / 2)):
                q, g = items[int(i)]
                if q.get("net") != net and g.intersects(line.buffer(w / 2)):
                    hit = True
                    break
            if not hit:
                out.append((lane, l, pad))
    return out


# ----------------------------------------------------------------------------- validation
# ----------------------------------------------------------------------------- per-pad entry rules
ENTRY_DEG = 10.0      # degrees off the outline normal the crossing piece of a rule-D entry may run
MASK_REACH = 1.0      # mm beyond a land within which other nets' mask apertures are looked at


class PadRule:
    """How copper may end on one pad (the plan's copy; every producer and checker reads it):

    - **Rule D** (`targets`): pad_entry.centreline_targets on the land, the crossing within
      ENTRY_DEG of the outline normal, no copper past the land (pad_entry.overhang), and no
      approach that leaves less than the board's solder-mask web to another net's aperture
      (`mask_on`).
    - **Neck** (`neck`): power_copper.neck_rule for the lands of two-terminal SMD parts, by the
      assembly process, the land's package class and the part's series current; None: no neck.
    - **Current** (`current_a`, `need`): the pad's current (power_copper.pad_currents on the
      operating facts) and the width it asks (power_copper.current_need), the floor of any neck.
    The frame and the mask apertures are computed on first use and kept."""

    __slots__ = ("idx", "ref", "number", "net", "layers", "smd", "neck", "series_a", "current_a", "need",
                 "two_terminal", "_pad", "_plan", "_land", "_frame", "_mask")

    def __init__(self, idx, pad, plan):
        self.idx, self._pad, self._plan = idx, pad, plan
        self.ref, self.number, self.net = pad.get("ref"), pad.get("number") or pad.get("pin"), pad.get("net") or ""
        self.layers = tuple(pad.get("layers") or ())
        self.smd = pad.get("attr") == "smd"
        self.neck, self.series_a, self.current_a, self.need = None, 0.0, 0.0, 0.0
        self.two_terminal = False
        self._land = self._frame = None
        self._mask = {}

    def __repr__(self):
        return f"PadRule({self.ref}.{self.number}, {self.net!r}, neck={self.neck}, need={self.need:.3f})"

    @property
    def land(self):
        """The land's copper as the router sees it (the DSN shape, else the union of its layers)."""
        if self._land is None:
            dsn, real = _pad_shapes(self._pad)
            g = dsn
            if g is None or g.is_empty:
                vals = [x for x in real.values() if x is not None and not x.is_empty]
                g = unary_union(vals) if vals else Polygon()
            self._land = g
        return self._land

    @property
    def frame(self):
        """pad_entry.pad_frame of the land: (centre, long axis u, normal v, long side, short side)."""
        if self._frame is None:
            from . import pad_entry as PE
            self._frame = PE.pad_frame(self.land)
        return self._frame

    @property
    def land_w(self):
        return self.frame[4]

    def mask_on(self, layer):
        """(apertures, web) on `layer`: the solder-mask openings near the land that expose other
        nets' copper (their pads grown by their mask expansion, and drawn openings that expose
        this pad's net and another), and the board's minimum mask web; None when no mask check
        applies (inner layer, bridges allowed or ignored, nothing near)."""
        if layer not in self._mask:
            m = self._plan.mask
            self._mask[layer] = m.near(self, layer) if m is not None else None
        return self._mask[layer]

    def width_at(self, w, min_w=0.0):
        """The width of the final piece for copper of width w: w, or the neck (never below the
        current's need nor min_w) where w is wider; and the stub the wide copper then keeps off the
        outline (pad_entry.NECK_LEN + w/2), else None."""
        from . import pad_entry as PE
        if self.neck is None or w <= self.neck + 1e-9:
            return w, None
        wn = max(self.neck, self.need, min_w)
        if wn >= w - 1e-9:
            return w, None
        return wn, PE.NECK_LEN + w / 2

    def targets(self, release, width, land=None, layer=None, stub=None, check_overhang=True):
        """Rule-D targets [(approach point a, end, kind)] from `release` at `width` (pad_entry.
        centreline_targets with this pad's rules); `land`: the copper to enter (default the pad's
        own), `layer`: for the mask web."""
        from . import pad_entry as PE
        return PE.centreline_targets(self.land if land is None else land, release, width, stub=stub,
                                     max_deg=ENTRY_DEG, check_overhang=check_overhang,
                                     mask=self.mask_on(layer) if layer is not None else None)


class _MaskIndex:
    """Other nets' mask apertures per outer layer, for PadRule.mask_on (built on first use)."""

    def __init__(self, info, plan, sev):
        self.info, self.plan = info, plan
        cu = plan.copper
        self.outer = {cu[0]: "F", cu[-1]: "B"} if cu else {}
        self.on = not _severity_ignored(sev, "solder_mask_bridge")
        s = info.get("settings") or {}
        self.web = float(s.get("mask_min_web", 0.0) or 0.0)
        self._trees = None

    def _build(self):
        self._trees = {}
        for l, side in self.outer.items():
            geoms, owners = [], []
            for i, pad in enumerate(self.info.get("pads") or []):
                if not pad.get("net") or l not in (pad.get("layers") or ()) or side not in (pad.get("mask") or {}):
                    continue
                _dsn, real = _pad_shapes(pad)
                g = real.get(l)
                if g is None or g.is_empty:
                    continue
                e = float(pad["mask"][side] or 0.0)
                ap = g.buffer(e, quad_segs=8) if e > 0 else g
                geoms.append(ap)
                owners.append((pad.get("net"), pad.get("comp")))
            for layer, geo, _why, nets in self.plan.bridging_openings:
                if layer == l and len(nets) > 1:
                    geoms.append(geo)
                    owners.append((tuple(nets), None))
            self._trees[l] = (shapely.STRtree(geoms) if geoms else None, geoms, owners)

    def near(self, rule, layer):
        if not self.on or layer not in self.outer or rule._pad.get("allow_bridges"):
            return None
        if self._trees is None:
            self._build()
        tree, geoms, owners = self._trees.get(layer, (None, [], []))
        if tree is None:
            return None
        land = rule.land
        out = []
        for k in tree.query(land.buffer(MASK_REACH + max(rule.frame[3], 0.0))):
            net, comp = owners[int(k)]
            if isinstance(net, tuple):
                if rule.net not in net:
                    continue                 # an opening this net never reaches (a keepout for it)
            elif net == rule.net:
                continue
            out.append(geoms[int(k)])
        return (out, self.web) if out else None


_ROLES = {}


def _roles(board_path, nets, opts):
    """(power, ground) net sets: opts "power" / "ground" when given; else the physics brief's rails
    and grounds (haslam.circuit.brief, as power_copper.classify; cached per board content) together with
    the nets pad_entry.current_net names a rail or ground (on the 12 pad-entry boards the brief
    finds 24 rails the names miss, V_BATT, PWRIN, IPSOUT..., and misses 2 they find, secsense 3V3
    and VIN); switch nodes never. Names alone when no brief can be built."""
    from . import pad_entry as PE
    from . import power_copper as PC
    g_n = {n for n in nets if PE.GND_RE.search(n.rsplit("/", 1)[-1])}
    p_n = {n for n in nets if n not in g_n and PE.current_net(n)}
    p_b, g_b, sw = set(), set(), set()
    brief = opts.get("brief")
    if brief is None and board_path:
        try:
            import hashlib
            key = hashlib.sha1(Path(board_path).read_bytes()).hexdigest()      # staged copies share it
        except OSError:
            key = None
        if key is not None and key not in _ROLES:
            try:
                from haslam.board.kicad_file import load
                from haslam.circuit.brief import build
                b = load(board_path)
                _ROLES.clear() if len(_ROLES) > 64 else None
                _ROLES[key] = (build(b),)
            except Exception:                       # noqa: BLE001 - names are the fallback
                _ROLES[key] = None
        hit = _ROLES.get(key) if key is not None else None
        if hit is not None:
            brief = hit[0]
    if brief is not None:
        p_b, g_b, sw, _v = PC.classify(brief, nets)
    ground = set(opts["ground"]) if opts.get("ground") is not None else (g_n | g_b)
    power = set(opts["power"]) if opts.get("power") is not None else ((p_n | p_b) - ground - set(sw))
    return power, ground


def _pad_rules(info, p, board_path, opts, sev):
    """Fill p.pad_rules, p.process and p.hazards (see PadRule). Rails and grounds from the brief and
    the names (_roles), currents from the operating facts (opts "operating", else the project's
    HASLAM_OPERATING, as power_copper)."""
    from . import pad_entry as PE
    from . import power_copper as PC
    pads = info.get("pads") or []
    for i, pad in enumerate(pads):
        if pad.get("pin") and pad.get("layers") and pad.get("net"):
            p.pad_rules[i] = PadRule(i, pad, p)
    p.mask = _MaskIndex(info, p, sev)
    nets = {r.net for r in p.pad_rules.values()}
    power, ground = _roles(board_path, nets, opts)
    op = PC._operating(board_path, opts.get("operating")) if board_path else None
    asm = ((op or {}).get("requirements") or {}).get("assembly") or {}
    p.process = PC.process_of(asm)
    margin = float(opts.get("current_margin", PC.DEFAULTS["current_margin"]))
    pad_nets = [(r.ref, r.net) for r in p.pad_rules.values()]
    nets_of = {}
    for ref, net in pad_nets:
        nets_of.setdefault(ref, set()).add(net)
    cur = PC.pad_currents(op, pad_nets, power, ground) if op else {}
    net_cur = PC.net_currents(op, nets_of, power, ground) if op else {}
    for r in p.pad_rules.values():
        r.current_a = cur.get((r.ref, r.net), 0.0)
        r.need = PC.current_need(r.current_a, margin)
    # necks: the copper pads of each part (pads with no net count: a two-terminal part has two)
    by_comp = {}
    for i, pad in enumerate(pads):
        if pad.get("pin") and pad.get("layers") and pad.get("comp") is not None:
            by_comp.setdefault(pad.get("comp"), []).append(i)
    lands = {}
    for comp, idxs in by_comp.items():
        if len(idxs) != 2 or not all(pads[i].get("attr") == "smd" for i in idxs):
            continue
        lands[comp] = [(i, True, pads[i].get("net") or "",
                        p.pad_rules[i].land_w if i in p.pad_rules else PadRule(i, pads[i], p).land_w) for i in idxs]
    necks, series = PC.land_necks(lands, power, ground, net_cur, p.process, margin)
    if PC.neck_mode(opts.get("neck", True)) == "none":
        necks = {}
    for i, w in necks.items():
        if i in p.pad_rules:
            p.pad_rules[i].neck = w
    for i, a in series.items():
        r = p.pad_rules.get(i)
        if r is None:
            continue
        r.two_terminal, r.series_a = True, a
        need = PC.current_need(a, margin)
        if a > 0 and need >= r.land_w:
            # the rail's current needs more copper than the land: no neck, and the land is enlarged
            p.hazards.append(PE.land_hazard(r.ref, r.number, r.net, need, r.land_w, need, a))


def validate(info, board_path):
    """Compare this module's rule resolution with KiCad's own engine on the probes
    (single-item constraints: track width, via diameter and drill, own clearance of
    tracks, vias and pads). Returns counts and the first mismatches."""
    rb = rule_board(info, board_path)
    cu = info["copper"]
    out = dict(checked=0, mismatched=0, examples=[])

    def check(what, mine, kicad):
        out["checked"] += 1
        if (mine is None) != (kicad is None) or (mine is not None and abs(mine - kicad) > 1e-6):
            out["mismatched"] += 1
            if len(out["examples"]) < 20:
                out["examples"].append(dict(what=what, ours=mine, kicad=kicad))

    for net, pr in info["probes"].items():
        for l in cu:
            ti = net_item(info, net, "track", l, width=0.1)
            c = R.evaluate(rb, "track_width", ti, None, l)
            kw = (pr["track"].get(l) or {}).get("width") or [None, None, None]
            check(f"track_width min {net} {l}", c.min, kw[0])
            check(f"track_width opt {net} {l}", c.opt if c.opt is not None else c.min, kw[1] if kw[1] is not None else kw[0])
            check(f"track_width max {net} {l}", c.max, kw[2])
            cl = R.evaluate(rb, "clearance", ti, None, l)
            check(f"track clearance {net} {l}", cl.min or 0.0, pr["track"][l]["clearance"])
            vi = net_item(info, net, "via", l)
            cv = R.evaluate(rb, "clearance", vi, None, l)
            check(f"via clearance {net} {l}", cv.min or 0.0, pr["via"]["clearance"][l])
            an = R.evaluate(rb, "annular_width", vi, None, l)
            check(f"via annulus {net} {l}", an.min or 0.0, pr["via"]["annulus"][l])
        vi = net_item(info, net, "via")
        for ctype, key in (("via_diameter", "diameter"), ("hole_size", "drill")):
            c = R.evaluate(rb, ctype, vi, None, None)
            k = pr["via"][key] or [None, None, None]
            check(f"{ctype} min {net}", c.min, k[0])
            check(f"{ctype} max {net}", c.max, k[2])
    for pad in info["pads"]:
        pi = pad_item(info, pad)
        ctype = "hole_clearance" if pad.get("attr") == "npth" else "clearance"
        for l, v in (pad.get("own_clearance") or {}).items():
            c = R.evaluate(rb, ctype, pi, None, l)
            check(f"pad {ctype} {pad['ref']}.{pad['number']} {l}", c.min or 0.0, v)
    out["unsupported"] = sorted(rb.unsupported)
    out["rule_errors"] = rb.errors
    out["dru_rejected"] = rb.dru_rejected
    return out
