# haslam place: the placer, what works, what did not

Scope: hub for `haslam place`: pipeline stages → modules, budgets, and where each result lives. Not here: mechanism and runs -> research pages linked per section (defensive publications, canonical for numbers).
Keys: haslam place, physics-first placer, pipeline.py, Problem, brief, macros, seed, CP-SAT floorplan, FastAnnealer, numba engine, legalize, ExactModel, exact closed loop, fix_order, fix_silk, KiCad loop, human gate, labels, --fix-class, mech_rules, routability estimators, probe-select, dense sensor boards, pmw3610, copper logos, artwork on copper, netless copper, copper text

## Pipeline

Source [`haslam/src/haslam/place/`](../../../haslam/src/haslam/place/), entry `haslam place IN OUT` ([cli.py](../../../haslam/src/haslam/cli.py)), stages in [pipeline.py](../../../haslam/src/haslam/place/pipeline.py).

| Stage | What it does | Module | Detail |
|---|---|---|---|
| Problem | Movable and fixed parts (locked, Edge.Cuts carriers, `--fix`), grid rectangles per rotation, outline cover, fixed copper and text, keepouts | `problem.py` | [placer § 6](../../research/placement/haslam-placer.md#idea-and-how-it-works) |
| Brief | Net roles (ground ×0.1, power ×0.2) and, with physics, structures: decaps, hot loops, crystals, protection chains ([comprehension](../physics/comprehension.md)) | `stubs.py`, `haslam.circuit` | [brief](../../research/placement/haslam-comprehension-brief.md) |
| Macros | Each structure's top-K rigid layouts (CP-SAT), protection-order rules of connector chains | `clusters.py` | placer § 3 |
| Seed | Quadratic placement, connectors anchored to the nearest edge, spreading; CP-SAT floorplan (NoOverlap2D, 4 rotations, macros with their layouts, HPWL + small displacement) up to `FLOORPLAN_MAX_ITEMS`, bisection spread above | `seed.py`, `cpsat.py` | placer § 1, 2, 4 |
| Anneal | Numba engine (Python reference `anneal.py`): HPWL, place terms (utilization priced linearly, saturated at 3× budget), legality ramp, displacement, protection order, soft silk/channel grids, label anchors | `engine.py`, `slowmoves.py`, `anneal.py` | placer § 5 |
| Legalize | Windowed CP-SAT, greedy fallback, then the exact model | `legalize.py`, `_fastlegal.py` | placer § 6 |
| Exact closed loop | Per-part polygon check; repair moves each offender to the nearest grid-free, exactly clean spot, with eviction, re-seed and lookahead escalation | `exact.py` | [exact legality](../../research/placement/haslam-exact-legality.md) |
| Order pass | Puts protection parts back between connector and protected part within a physics bound | `exact.fix_order` | same |
| Silk pass | Moves the smaller part of each silk conflict within +3% physics and +10% local HPWL | `exact.fix_silk` | same |
| KiCad loop | kicad-cli DRC on the written board; findings become constraints; repair; rewrite; up to 6 rounds | `cli._kicad_loop`, `exact.kicad_feedback` | same |

- Budget: finish in min(0.85·time − 10 s, 20 s + 3 s per movable part); annealer counts CPU seconds; CP-SAT wall seconds with `--workers` threads; split C median 11.7k moves/s ([split C sweep](../../../bench/results/2026-10-23-place-split-c-e171267.md)) [C].
- Moves of physics parts and macros are compiled too: `haslam.physics.flat` holds the place terms as arrays, `place/slowmoves.py` draws, prices and decides on them, draw for draw what the Python methods of `FastAnnealer` do. 40 boards (44-904 pads, 1,000 moves per part, 2026-12-24): identical final placement, 64 µs per such move instead of 211 µs (pooled CPU), anneal 2.4x as fast. A term class without a form in `flat.py`, or one whose arrays disagree with `Terms` at the start pose, leaves the whole run to Python (`FastAnnealer.python_why`, logged): a new or changed component in `structures.py` needs its form there [C].
- Each numba kernel gets the engine's state tuple by value: every extra field costs move rate (12 fields ≈ 10%), so label and silk data are packed into two arrays [C].

## Defaults decided in 2026-11

- **Severity ladder** (`--severity`, default `strict_then_level_c`). Courtyards, copper-to-edge, rule areas, clearance, shorts and hole clearance are errors whatever the project says. On a project that waives courtyard overlap, haslam places with drawn courtyards (`strict`, no body relaxation) in 55% of `--time`; only if that leaves placement errors (the exact check, or KiCad's verdict after the KiCad rounds) does it place again with courtyards taken in 0.15 mm (IPC Level C, `level_c`), body relaxation last. Each rung keeps 15% of its share for its KiCad loop; a rung KiCad judged beats one it did not, else level_c is kept unless strict was better by KiCad's counts. On 113 waiving boards strict was legal under the real rules on 46% of runs against level_c's 28%, but left 12 boards with placement shorts against 6. `strict`, `level_c`, `board` remain options -> [exact legality](../../research/placement/haslam-exact-legality.md).
- **Body relaxation** (`relax_bodies`, default `escalate`: only when legalization fails; `off`, `auto`).
- **Report hazards.** The report closes with `hazards` and `hazard_summary` ([hazards](../architecture/hazards.md)): each relaxed part gets `body_overlap` (block) when its body lies over another part, else `body_relaxed` (info), plus `severity_fallback` and `connector_off_edge`. The written board is rechecked with the safety checks forced on (`--recheck`), whatever profile the placer used.
- **Wire-length outliers** (report `hpwl_outliers`, read-only, `haslam.place.hpwl_report`; also in the joint loop's `place` info). Signal nets whose HPWL is ≥ 3× `cluster_mm` (√ of their parts' summed areas: the HPWL of those parts packed side by side) and ≥ 2× the board's median net HPWL, largest excess first (top 10), each with its parts and `far_part`; `shared_parts` names parts on several outliers. On bme280-array's routed placement: 9 of 35 signal nets, 410 mm excess, the 8 longest the mux U4's channel buses (CH4–CH7, 46–64 mm against a 20 mm median): the mux at the array's end fans them across the field (F34).
- **Edge connectors** (`connector_edge`, default 2). Plain `place` pins free USB, barrel, RJ, video and SMA/BNC parts to the outer edge, facing out; the old "connector edge pull" term was dropped only for `*-fixed` tasks -> [fixed interface](../../research/placement/haslam-fixed-interface.md#edge-connectors-in-plain-place-mode-2026-11).
- **Crossing term** (`place_w_xing`, default 2 mm of weighted HPWL per ratsnest crossing, `haslam.place.crossings`). On because it cuts ratsnest crossings to 0.62x without harming opens (−1.7 % [−7.1, +3.7]), DRC errors (−2 %) or legality on 26 placement-fail boards (xing-ext-m6): a cleaner ratsnest is adopted for itself (user decision 2026-11-21), not for an opens gain -> [xing-ext plan](../../../tools/haslamres/experiments/placement-routability-xing-ext/PLAN.md).
- **Routing margin** (`place_margin` −1, auto, gated to boards with at least 4 pads/cm²/layer, capped per region): −14 % per-attempt opens on 44 dense boards (margin-gate-m6) -> [margin gate](../../research/placement/margin-gate-2611.md).
- **Channel term** (`place_w_chan` 3, `haslam.place.exact.channel_grid`: pad halos of two parts overlapping / mean part area). On behind two gates: `place_chan_util_gate` 1 scales the weight by movable-part utilization (full at ≤ 0.65, zero at ≥ 0.70, `pipeline.util_gate`); `place_chan_header_gate` 1 switches it off on a board with a movable edge header that fits nowhere (`pipeline.header_gate`). chan-ladder (96 boards, k 3): opens −13.6 % [−17.7, −9.4], legality and DRC guards held (commit b798c5b). Earlier A/Bs -> [placement routability](../../research/placement/placement-routability-2611.md), [crowded headers](../../research/placement/crowded-headers-2611.md).
- **Custom pads** (`place_custom_pad_copper` 1): a custom pad is its anchor plus primitives (`problem.pad_lib_rect`), not the anchor alone; between-part shorts 13 → 0 on the 10 custom-pad ladder boards (chan-stack-fix, commit d6cface; [channel-term-and-custom-pads-2611](../../research/placement/channel-term-and-custom-pads-2611.md)).
- **Padstacks**: a pad whose copper differs by layer is cleared on each side by that side's shape (`legalize.pad_faces`), at the edge and round holes by all of them.
- **Barrier split** (`barrier_split` 2, `haslam.place.barriers`): each region of a board split by voids or all-copper keepouts is placed on its own after a probe that each region can legalize its parts (`fit_split`); barrier-fit2-ab-m6: per-attempt opens −28 % [−42, −13] on 46 split boards -> [barriers](../../research/placement/barriers-voids-2611.md). `barrier_net_weight` 1 (off).
- **Zone keep-out** (`zone_keepout` 1, `haslam.place.zones`) on; zone pull off (`zone_pull` 0) -> [zone-aware placement](../../research/placement/zone-aware-placement.md).
- **Tight parts first** (`anchor_tight` 1): a big part with no spot free of the fixed geometry is fixed before the seed -> [anchor tight parts](../../research/placement/anchor-tight-parts.md).
- **Relations** (`--intent FILE`, else the board's own `<stem>.haslam_intent.json`): holds, edge pins, rotation sets, keep-ins, pulls and the relation term -> [llm-relations](llm-relations.md).
- **Rail feed loss** (`power_pull` "i2r", `haslam.physics.build._power_feeds`): I²R of every rail the DC plan feeds and whose voltage is known, each pad at its planned current over the net's minimum spanning tree, against 1 % (`LOSS_SHARE`) of the power delivered; grounds, rails a zone of their own carries and rails too light to matter are left out. Beside the distribution term (`distribution` 1, drop budget), not in its place. rail-place-1 (104 boards, k 2): rail loss of fully connected boards −16.9 % [−25.7, −9.5], clean +3.4 points [+0.5, +6.7], opens, errors and physics sum no worse; with `distribution` 0 no gain (rail loss +10.4 % [−17.6, +21.2]).
- **Off by default:** RUDY congestion (`place_w_cong` 0, [routability estimators](../../research/placement/haslam-routability-estimators.md)), equal to its old value on A/B placement-decide-staged; escape bands (`escape_band` 0, escape-ab3) -> [escape keep-outs](../../research/placement/escape-keepouts.md); untangle pass (`place_untangle` 0); pad-to-edge channels (`place_chan_edge` 0); edge-header pins, edge slots and the finer grid (`place_edge_headers`, `place_edge_slot`, `place_edge_pose_clear`, `place_edge_header_pairs` 0, `place_fine_grid_util` 0); power-pin room and approach terms (`power_room`, `power_approach` 0, `haslam.place.power_room`); bulk-cap pull (`power_pull` "bulk"); exact repack (`exact_repack` 0, `haslam.place.repack`).
- **Where settings live:** `haslam.route.constraints.DEFAULTS`; a project text variable `HASLAM_<NAME>` wins over the run's opts, which win over the default (`setting`). `haslam place` has flags only for `--severity` and `--relax-bodies`; annealer weights for experiments go through `--anneal-args`; `python -m haslam.joint.cli` takes any setting as `--set KEY=VALUE`.

## Copper without a net

Artwork, marks and texts on copper carry no net: every net, the drills and the board edge keep their clearance from them. Nothing moves, scales or drops them at board level; mask openings and silkscreen drawn with them stay where they are too.

| Copper | Placer | Router export, last mile, link repair | Module stage |
|---|---|---|---|
| Board-level shapes (`gr_*`), on one copper layer or several, with or without mask (`(layers "F.Cu" "F.Mask")`) | `problem.fixed_copper`, `inner_copper` (drilled pads only) | `constraints.plan` obstacles from `pcbnew_bridge.route_info` | `Board.netless` |
| Board-level texts, knockout included | `fixed_text`, `inner_text`: boxes on the grid, KiCad's outlines in the exact check | same | `Board.netless`, as boxes |
| Shapes in a footprint | `Footprint.graphics`, moves with the part | same | `stage.copper.footprint_copper` |
| Texts in a footprint | `Footprint.cu_text`, per quarter turn as silkscreen | same | same, as boxes |

- Function is not guessed: copper without a net is an obstacle whether it is a logo or an antenna. Copper inside a footprint keeps its place in the footprint. A footprint with copper and no pads is placed like any part; lock it, and it stays.
- A footprint's text wholly beside the board (a sheet's note, a frame) is no edge error, as in KiCad; one longer than the board holds no room on it.
- Not read: text boxes, tables, dimensions and bar codes on copper (the router and KiCad's DRC see them).
- Test boards: `bench/suites/mech/netless-copper.txt`.

## Where the rest lives

| Subject | Page |
|---|---|
| Exact model checks (incl. board copper text as glyph outlines), KiCad-loop blame rules, retry, safety net, silkscreen model, board silk labels, human gate (caught every model bug shipped: run it after any change to `haslam.place.exact`) | [exact legality](../../research/placement/haslam-exact-legality.md#human-gate) |
| `--fix`, `--fix-class` (the benchmark's own place-fixed rules, [mech_rules](../../../bench/src/haslambench/kicad_scripts/mech_rules.py)), classifier counts on 112 boards, fixed-interface 6-board test | [fixed interface](../../research/placement/haslam-fixed-interface.md) |
| RUDY, channel term, cut capacity, corridor overflow, pour fragmentation, probe-select, edge pull, free angles | [routability estimators](../../research/placement/haslam-routability-estimators.md) |
| Runs (split C legal 72/72; physics 1,410 vs human 4,392; split C clean 30/78 vs human 43/78), physics ablation, routability probe, open problems (dense sensor boards, split-C routability) | [haslam placer](../../research/placement/haslam-placer.md) |
| Place terms (physics) | [physics terms](../../research/placement/haslam-physics-terms.md), [place-terms](../physics/place-terms.md) |

## Sources

- Results: [physics ablation](../../../bench/results/2026-10-24-place-physics-ablation-1ef5bf1.md), [routability probe](../../../bench/results/2026-10-24-place-routability-probe-1ef5bf1.md), [pipeline A+B](../../../bench/results/2026-10-24-pipeline-ab-c9c49d6.md), [pipeline C](../../../bench/results/2026-10-24-pipeline-c-c9c49d6.md), [split C sweep](../../../bench/results/2026-10-23-place-split-c-e171267.md), [full benchmark](../../../bench/results/2026-10-24-full-benchmark-03096d9.md)
- Study tools under [`tools/research/place/`](../../../tools/research/place/): `humangate.py`, `labels.py`, `fixed.py`, `anglepolish.py`, `csweep.py`
- Related: [legalization](legalization.md), [strategy candidates](strategy-candidates.md), [Freerouting bridge](../routing/freerouting-constraint-bridge.md), [status 2026-10-25](../architecture/status-2026-10-25.md)
