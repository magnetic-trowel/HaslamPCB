# haslam staged: place, then route with the bridge

**Status:** worked; it is the benchmark's control. Weak point: our placements leave more opens than the human ones. On the October merit boards staged leaves more opens than the bridge on the human placement on 55 boards, fewer on 13 ([merit-213](merit-213.md)); on `s2-merit213` 47 against 10, and there its clean lead (63 vs 58 boards) comes from re-placing away errors in the human placement ([audit-2611b](../audit-2611b.md#corrected-beliefs)).
**First published:** 2026-10-23, commit [7bd163f](https://github.com/magnetic-trowel/HaslamPCB/commit/7bd163f432a0ce4aeb115e0bc87f3777f70f4e2e) on branch `claude/vigilant-mayer-i91rrr` (as `--max-iters 0` of the joint loop; pipeline A/B at [c9c49d6](https://github.com/magnetic-trowel/HaslamPCB/commit/c9c49d6bd21128a526a9b1386a56e8ec875068db)).

Scope: the sequential haslam baseline: [`haslam place`](../placement/haslam-placer.md) with physics, then the [haslam Freerouting bridge](../routing/haslam-freerouting-bridge.md) with [last mile](../routing/haslam-last-mile.md); no module stage, windows or finishing stage. Not here: staged arms of the joint A/B runs (4814e11, 0465818, last-mile local) -> [haslam-joint-loop.md](haslam-joint-loop.md#results); fixed-interface tasks (`place-fixed`, `joint-fixed`) -> [haslam-fixed-interface](../placement/haslam-fixed-interface.md).
Keys: haslam staged, staged pipeline, haslam staged (restarts), `--max-iters 0 --no-modules`, place task, bridge probe, last mile, split C, connectors moved

Merit method **"haslam staged (restarts)"**: `haslam.joint.cli run --max-iters 0 --no-modules`, `joint-fixed`, 900 s base budget, 4-way restart wrapper with resume, haslam `78d3de7`: cp1 0.291, completion 0.906 on 213 boards ([merit-213](merit-213.md)). The sprint control runs the same flags, one attempt per seed, under counted work ([default flow](../../STATE.md#default-flow)).

## Idea and how it works

1. `haslam place` (seed, macros, CP-SAT floorplan, annealer with the [fast physics terms](../placement/haslam-physics-terms.md), [exact legality and the KiCad DRC loop](../placement/haslam-exact-legality.md)); 30% of the wall budget inside `haslam.joint.cli`.
2. Bridge: KiCad rules → constraint-complete Specctra DSN, hardened Freerouting, DRC-driven [repair rounds](../routing/haslam-repair-loop.md), then the grid last mile (bridge default since [c9c49d6](https://github.com/magnetic-trowel/HaslamPCB/commit/c9c49d6bd21128a526a9b1386a56e8ec875068db)).
   Since 2026-12-19 the bridge first plans reference planes on the inner layers (`haslam.route.ref_planes`, per board none, ground, or ground and one rail), since #315 also on boards whose input has none. `plane-choice30`: physics lower on 25 of 30 joint-fixed boards and 24 of 30 route tasks, ratio 0.74 [0.66, 0.83], completion unchanged; one constant (`ROOM_SIGMA`) was fitted on the same 30 boards and a held-out test is owed. A routed, ground-filled inner layer did not work: [dead-ends-2612 § 5](../dead-ends-2612.md#5-plane-continuum-one-plane-plus-a-routed-ground-filled-inner-layer).
3. Judge: kicad-cli DRC on the re-opened board (haslambench scorer).

Same code = the joint loop's iteration 0 ([haslam-joint-loop](haslam-joint-loop.md)), so the loop's worst case equals staged. Pipeline runs below ran placer and router as two haslambench steps (`place` task scored with the router as probe); 9,000 s runs used the `joint` task kind.

## What we tried

- `place` tasks (connectors free, task spec 6), routed by the bridge + last mile as haslambench probe, vs the human placement routed by the same probe: A+B (33 boards, k = 2, 1800 s) and split C (78 tasks with movable parts, k = 1, 3600 s).
- Full benchmark at [03096d9](https://github.com/magnetic-trowel/HaslamPCB/commit/03096d9fa4203cb6983f39592438c88410c674b7): A+B placements routed by the 4-way restart portfolio.
- `joint` tasks at [4814e11](https://github.com/magnetic-trowel/HaslamPCB/commit/4814e11fbd34efeeaca6646f631083f54d9713df) (staged vs joint vs human + Freerouting, 33 boards, k = 2, 9,000 s) and local 6 split-B boards, seeds 0/1, 900 s, with and without the last mile: → [haslam-joint-loop.md](haslam-joint-loop.md#results).

## Results

| run | ours (haslam place) | human placement | source |
|---|---|---|---|
| A+B, bridge + last mile probe, 1800 s, k = 2: legal, cp1, cpk, completion | 65/66, **0.909**, 0.939, 0.997 | 66/66, 0.909, 0.939, 0.998 | [pipeline-ab-c9c49d6](../../../bench/results/2026-10-24-pipeline-ab-c9c49d6.md) |
| A+B, 4-way portfolio probe, k = 2: cp1, cpk, completion | 0.939, 0.939, 0.997; HPWL 0.724x human | **1.000**, 1.000, 1.0 | [full-benchmark-03096d9](../../../bench/results/2026-10-24-full-benchmark-03096d9.md) |
| split C, bridge + last mile, 3600 s, k = 1: legal, clean, completion | 77/78, **30/78** (0.385), 0.907 | 78/78, **43/78** (0.551), 0.964 | [pipeline-c-c9c49d6](../../../bench/results/2026-10-24-pipeline-c-c9c49d6.md) |
| A+B `joint` kind, 9,000 s (staged arm): cp1, cpk; module ratio vs human | 0.879, **0.939** (best cpk of all arms); 0.824 | → [haslam-joint-loop.md](haslam-joint-loop.md#results) | [joint-ab-4814e11](../../../bench/results/2026-10-24-joint-ab-4814e11.md) |

- A+B per board (bridge probe): ours worse on paw3395, badjeff-pmw3610 and paw3222 attempt 0 (illegal placement); better on emmc-interposer, olimex dcdc-50-5-12 and siderakb-pmw3610 (the board no router had closed on the human placement).
- Split C: 15 boards route clean only on the human placement, 2 only on ours; our placements add silk_overlap 15, solder_mask_bridge 2, hole_clearance 2, copper_edge_clearance 2 to the starved_thermal 23 both share.
- One single-run benchmark each; split C is k = 1. Rows not all comparable: task specs (6 vs 8), router versions and budgets differ.

## Stage modules (opt-in)

`--set stage_modules=auto` builds a menu of synthesized power stages in the run and holds the picked one as a rigid module with its copper (`haslam.stage`); off by default, a hold-by-default branch (`stage/builder-integration`) is not on main. Measured 2026-12:

- **stage-vs-elastic** (43 boards with converters that staged routes clean, 3 seeds): clean 124 of 129 runs against 122 without modules; layout loss ×0.87 [0.77, 0.96], hot-loop inductance ×0.51 [0.36, 0.71]; vias ×1.25, switch-node loss ×1.17, CPU ×5.6.
- **j101-default-stages** (19 boards, 3 seeds): cp1 0.947 → 1.000 (not significant), Σu 10.56 → 9.30, median CPU 360 → 2,485 s.

## Verdict

- **A+B: worked.** Our placement costs nothing in routability and carries better physics (module ratio 0.824x human after routing at 9,000 s). Part of the A+B advantage came from moving connectors, which a designer cannot do ("placer advantage from moving connectors is not real", [status-2026-10-25](../../topics/architecture/status-2026-10-25.md)); this led to the fixed-interface task kinds.
- **Split C: did not hold.** On dense sensor boards our placer crowds the strip between sensor pins and edge, and no estimator predicted the failures → [haslam-placer open problems](../placement/haslam-placer.md#open-problems). The joint loop did not close the gap: it leaves more opens than staged ([merit-213](merit-213.md)).

## Code

- `PYTHONPATH=haslam/src python -m haslam.joint.cli run IN OUT --time S --seed N --max-iters 0 --no-modules` (the merit command), or `python -m haslam.cli place` followed by `python -m haslam.route.cli route`.
- `haslam/src/haslam/joint/{cli,loop,stages}.py`, `haslam/src/haslam/place/`, `haslam/src/haslam/route/`. A/B driver: `tools/research/joint/run_joint_ab.sh`; physics read-out [`tools/research/joint/joint_physics.py`](https://github.com/magnetic-trowel/HaslamPCB/blob/archive/research-prototypes-2611/tools/research/joint/joint_physics.py) (archived; successor `tools/haslamres/physics_board.py`).

## Related

[haslam-joint-loop](haslam-joint-loop.md), [haslam-placer](../placement/haslam-placer.md), [haslam-fixed-interface](../placement/haslam-fixed-interface.md), [restart portfolio](../routing/haslam-restart-portfolio.md).
