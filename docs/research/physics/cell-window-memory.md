<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Cell window solves: memory, the budget and the fallback

**Status:** merged (#200; lean preconditioner #266 `71154c00d`, 2026-12-14); constants checked at `ff8ae7808` (2026-12-25). §§ 1–5 describe the solver before #266: its peaks are 22–64 % above today's.

Scope: memory of `haslam.excite.hotloop`'s per-cell window solves, what holds memory during them, the memory budget
(`window_bytes`, `MAX_WINDOW_BYTES`), the out-of-memory fallback, and the accuracy of the coarser pitch it falls back
to. Not here: the window's own convergence study -> [field-solver-accuracy](field-solver-accuracy.md); how windows are
chosen -> [hot-loop-evaluation-runs](hot-loop-evaluation-runs.md).
Keys: cell window memory, evaluator memory, iterative solver, multigrid preconditioner, window_bytes, MAX_WINDOW_BYTES, HASLAM_CELL_WINDOW_GB, WindowTooLarge, window.coarsened, SuperLU out of memory, gstrf invalid arguments, splu_node_system, Operator._cache, obd-solar OOM, cell pitch 0.0625 vs 0.125

## 1. The failure

obd-solar (96 x 66 mm, 2 layers, GND pours; FRICTION.md #52, #57 on branch `obd-solar-e2e`): the evaluation was killed by
the OOM killer at 13.2 GB on a 15 GB host. The raster budget `MAX_CELLS` (1.2M cells x layers) let the U301 buck window
(1.08M cells) run at 0.0625 mm. Measured here without a limit: that window has 887k nodes, its LU 167M nonzeros, and it
peaked 12.7 GB above the RSS at its start (2168 s). U201's grown window (1.20M cells, 978k nodes) took 14.6 GB. The
whole run peaked at 15.9 GB RSS and took 95 min.

## 2. What holds memory

Probe (`probe_eval.py`, sources below): RSS sampled every 20 ms; per window solve its pitch, nodes, branches, LU
nonzeros and peak RSS above its start; at `cell_rows` entry the RSS and the largest holdings among `evaluate`'s locals.

| board | RSS at cell_rows | of it: board AC operator + network | DC operator + network | largest window peak above start |
|---|---|---|---|---|
| obd-solar | 0.95 GB | 0.25 GB | 0.18 GB | 14.6 GB (0.0625 mm) |
| jrsteensen ampcd-ddi (4 layers) | 1.95 GB | 0.73 GB | 0.49 GB | 2.5 GB |
| shazmeenshz flight-controller (4 layers) | 1.25 GB | 0.45 GB | 0.30 GB | 4.7 GB |
| other 6 boards | 0.14-1.08 GB | | | 0.3-3.5 GB |

1. The board solve's state is not the problem on this host: at most 2 GB at `cell_rows` (the "~7 GB resident" of the
   cloud run was not reproduced; it was measured as total RSS before the kill). A window solve alone needs up to 14.6 GB.
2. The kernel cache (`haslam.em.solve.Operator._cache`) kept every window's kernel tables to the end: RSS at each
   window's start climbed from 0.95 to 1.9 GB over obd-solar's 12 window solves (plus heap fragmentation after each
   large factorization: up to 4.2 GB at the last window's start). Fixed: a cell's window tables leave the cache with its
   row; the DC network and operator are freed after the heat band (commit fbc732f9). No value changes.
3. A subprocess per window was not needed: the parent's state is small (1), and forking after OpenMP threads started
   is unsafe with libgomp.

## 3. The estimate

Peak memory of a window solve is set by the preconditioner's SuperLU factor of the node system (MMD ordering); its fill
is 4-16 n log2 n nonzeros (more with more layers), and the peak is 50-170 bytes per nonzero with the branch arrays and
kernel tables. Over n nodes and L copper layers:

    window_bytes = 420 B x (1 + L / 2) x n log2 n      (before #266; 160 B since, § 6)

computed from the window's network before anything is factored. Over 30 window solves above 0.2 GB on 9 boards (7k-978k
nodes, 2 and 4 layers) it reads 1.02-2.3x the measured peak (median 1.2x); obd-solar's 887k- and 978k-node windows
1.16x and 1.12x.

## 4. The budget and the fallback

1. The budget is what a limit set on the process leaves (`window_budget`): `WINDOW_HEADROOM` (0.85) of the least of
   the cgroup's hard `memory.max` less its use and `ulimit -v` less the process size (`_available_bytes`; haslamq's soft
   `memory.high` lease is no limit). A window estimated over it is refused (`WindowTooLarge`) and solved at the next
   coarser pitch, as past `MAX_CELLS`; at the board's pitch the board values stand. So full resolution unless a set
   limit cannot hold it (obd-solar's 15 GB cloud container). `HASLAM_CELL_WINDOW_GB` sets an explicit cap instead (0:
   none). A first version used a fixed 6 GB so that a pitch never depends on the host; it coarsened obd-solar's three
   cells to 0.125 mm on a 251 GB host and was rejected: no made-up resolution budgets. A second version counted the
   host's free memory (MemAvailable) as well; on a shared host the pitch then depended on what else ran, and parallel
   evaluations sized their windows from memory the others were about to take (vorosegyes birdnest 32 GB in a parallel
   batch, 18.5 GB alone). It no longer counts (section 6): the result must not depend on the host's load.
2. A `MemoryError` inside a window solve (an allocation failing under a ulimit or a container limit) falls back the
   same way. SuperLU reports a failed allocation inside gstrf as `SystemError: gstrf was called with invalid arguments`
   (obd-solar's 978k-node window under a 14 GB address limit); `haslam.em.solve.splu_node_system` raises it as the
   `MemoryError` it is (commit 90e50c80).
3. Every refusal is in the row: `window.coarsened` lists the refused pitches and why; a window that falls back to the
   board values says so in `window.why`.

## 5. Results

obd-solar, routed-s1 with the J301 load fact, cells on, default pitch (0.0625 mm), PVOUT roles patch applied (the
U301 cell exists only with it):

| run | peak RSS | wall | U201 L / R | U301 buck L / R | U301 boost L / R | window pitches |
|---|---|---|---|---|---|---|
| before, unlimited memory | 15.9 GB | 95 min | 23.02 nH / 70.51 mOhm | 20.10 / 188.05 | 4.247 / 51.64 | 0.125 (MAX_CELLS), 0.0625, 0.0625 |
| before, `--cell-pitch 0.125` (layout.sh) | 6.1 GB | 28 min | 23.02 / 70.51 | 19.02 / 187.73 | 4.008 / 51.32 | 0.125 x 3 |
| after, default pitch | 6.1 GB | 44 min | 23.02 / 70.51 | 19.02 / 187.73 | 4.008 / 51.32 | 0.125 x 3, each listing its refused 0.0625 |
| after, budget off, `ulimit -v 14000000` | 11.5 GB | 27 min | 23.02 / 70.51 | 19.02 / 187.73 | 4.008 / 51.32 | 0.125 x 3, each 0.0625 refused "out of memory" |
| final: budget = available memory (about 135 GB), no raster cap | 24.5 GB | 177 min | 22.19 / 73.95 | 20.10 / 188.05 | 4.247 / 51.64 | 0.0625 x 3 (U201 6080 s, U301 2480 s and 1374 s) |

The final row's resolution is the default (commits 4db0234a, cbe15370): every window at full resolution (free memory
no longer counts, § 4; `layout.sh` and the design pipeline pass `--cell-pitch 0.125`); tiers identical to the
`--cell-pitch 0.125` run on this board (its priced overshoot and loop-loss terms move by under 2 %), at 3.9x the time.
Re-scored with cells on, the 12-board set (14 inputs, main against the branch): 13 identical in tiers, cell rows and
observations (no cap bound on them). solar-small A0 is the exception; tiers identical in every run, only the cells' AC loop
losses move (under 4 %):

| solar-small cell | main (raster cap) | branch, `ulimit -v 100000000` | branch, no ulimit |
|---|---|---|---|
| U101 buck (58 x 63 mm) | 0.125 mm: 6.251 nH / 19.21 mOhm | 0.0625: 6.109 / 18.78 | 0.0625: 6.109 / 18.78 (6770 s) |
| U101 boost (121 x 91 mm) | board values (0.25): 7.521 / 28.47 | board values (MemoryError at 0.0625 and 0.125) | 0.125: 7.574 / 28.85 (MemoryError at 0.0625; 15015 s) |
| U301 buck (99 x 39 mm) | 0.125: 1.716 / 44.14 | 0.125 (budget 16 GB: the address limit less the process) | 0.0625: 1.727 / 43.22 (3030 s) |
| peak RSS, wall | 2.8 h | 30 GB, 4.6 h | 48.6 GB, 7.6 h |

1. The evaluator scripts' `ulimit -v 100000000` (eval_intent.sh, ab_run.sh, new_board.sh) took resolution: address space
   runs far ahead of RSS, so after one big window the budget fell to 16 GB. They now limit only KiCad (the host's 40 GB
   rule) and the evaluator only when `HASLAM_EVAL_VMEM_KB` is set.
2. U101 boost at 0.0625 mm fails inside SuperLU with ~135 GB free and no limit ("malloc fails for local dworkptr[]"):
   not the host's memory; likely SuperLU's own size limits on a 3.5M-cell window (not confirmed). It falls back to
   0.125 mm, recorded in the row.

With the budget off, each 0.0625 mm window failed an allocation (two in SuperLU, one in numpy) and fell back; the
observations equal the budgeted run's and the `--cell-pitch 0.125` run's exactly. After a failed allocation the heap
stays large (RSS at the next window's start 6.8-7.7 GB), so the estimate is the guard and the fallback its safety net.

The 8 corpus boards with cells (10 cells; boards and operating facts of the evaluator-audit 12-board set): before and
after give identical observations at the default pitch (no window over the budget; largest estimate 5.3 GB). Peak RSS
-0.3 to +0.07 GB.

Accuracy of the fallback pitch: 0.125 mm against 0.0625 mm, same windows:

| board | cell | L_loop 0.0625 nH | 0.125 | dL | R_loop 0.0625 mOhm | 0.125 | dR | s 0.0625 / 0.125 |
|---|---|---|---|---|---|---|---|---|
| buildacubesat bq25306 | buck U1 | 1.486 | 1.515 | +2.0 % | 3.181 | 3.286 | +3.3 % | 280 / 35 |
| jrsteensen ampcd-ddi | buck IC2 | 0.605 | 0.628 | +3.8 % | 3.454 | 3.655 | +5.8 % | 170 / 31 |
| qubik bmps | buck U1 | 1.013 | 0.992 | -2.1 % | 3.107 | 3.133 | +0.8 % | 65 / 13 |
| martinberlin booster | boost U1 | 6.143 | 6.357 | +3.5 % | 14.51 | 15.70 | +8.2 % | 35 / 9 |
| robertpheller pnet-router | buck U401 | 2.981 | 2.911 | -2.3 % | 9.044 | 9.156 | +1.2 % | 84 / 21 |
| shazmeenshz flight-controller | buck U6 | 15.83 | 16.01 | +1.1 % | 78.19 | 71.35 | -8.7 % | 366 / 72 |
| sparkfun moto-bit | buck U2 | 1.374 | 1.413 | +2.8 % | 5.015 | 4.559 | -9.1 % | 223 / 40 |
| sparkfun moto-bit | half bridge U4 | 6.723 | 6.644 | -1.2 % | 18.64 | 18.74 | +0.5 % | 131 / 22 |
| therealeuax bench-psu | buck IC1 | 2.287 | 2.322 | +1.5 % | 6.430 | 6.563 | +2.1 % | 43 / 13 |
| obd-solar | buck U301 | 20.10 | 19.02 | -5.4 % | 188.05 | 187.73 | -0.2 % | 2191 / 230 |
| obd-solar | boost U301 | 4.247 | 4.008 | -5.6 % | 51.64 | 51.32 | -0.6 % | 984 / 130 |

L_loop within 6 %, R_loop within 9 %, 4-10x faster (the `CELL_PITCH` note's "0.125: up to 11 %" holds).

## 6. Where the memory went, and the lean preconditioner (2026-12)

An AMG node solver (pyamg smoothed aggregation) in place of the LU gave the same values but only 10-37 % less memory at
2-10x the time (vorosegyes birdnest 18.5 -> 11.6 GB, 1880 -> 16030 s), where SuperVoxHenry reports 12x on the same
Schur complement. A stage-by-stage profile (RSS sampled every 5 ms, large arrays mmapped so RSS is live memory) of
vorosegyes' boost window (0.0625 mm, 1.215M nodes, 4.83M branches, 2 layers, 4 sublayers) showed why:

| stage (main) | RSS GB | held after it |
|---|---|---|
| at the window | 0.56 | |
| BoardMesh, two Networks (circuit and edge model), kernel tables | 2.3 | Networks 0.46 each, tables 0.45 |
| Zn blocks inverted, as COO triplets | 6.6 | |
| Zn^-1 assembled as CSR | 11.0 | 1.47 (72.7M entries) |
| Sn = D^T Zn^-1 D | 8.1 | Sn 0.55 (27.4M), D and D^T 0.26 and their complex copies 0.5 |
| SuperLU of Sn | 12.3 | 265.8M nonzeros, ~5.3 |
| COCG | 15.7-16.3 | vectors and FFT arrays ~1.3 |

The preconditioner's assembly (32-byte triplets in several copies, the sparse products) took ~8 GB at 1.2M nodes,
5-6 kB per node, more than the LU; replacing the LU alone could not help much. Changes:

1. Zn^-1 is kept as its dense blocks (`BlockInverse`, 16 bytes per entry, built in pieces) and applied block by block;
   Sn is assembled from the blocks onto its CSR structure (which depends only on the network and is kept for the next
   frequency).
2. D and D^T are not stored: the products read the branches' end nodes, adding the same terms in the same order as
   the CSR products (bit-identical).
3. Sn's CSR copy is freed before SuperLU allocates the factor.
4. Preconditioner blocks of one cell (`PATCH` 1, was 2 x 2 cells). On the same window: the factor 266M -> 140M
   nonzeros, the blocks 4x smaller; COCG iterations 40 -> 39 at f_sw (151 -> 114 s), 134 -> 201 at 10 MHz (319 ->
   378 s); a synthetic 4-layer window (230k nodes): fill -41 %, peak -40 %. Converged values agree to 3e-9.
5. The window budget counts only a limit set on the process (section 4), not the host's free memory.

Results (hotloop-window arm A's runs: the human layouts, every window at 0.0625 mm; identical L_loop, R_loop, its
harmonics and mW_eq on every board below, to the digits reported):

Peak RSS GB / wall s of the whole evaluation; "cells" is the largest window's cells x layers; "lean" is changes 1-3
with 2 x 2-cell blocks, "after" all of them. Values identical to main where main ran.

| board | cells | main | lean | after |
|---|---|---|---|---|
| vorosegyes birdnest | 1.39M | 18.5 / 1880 | 10.7 / 1300 | 7.4 / 1344 |
| duanestorey hifi-amp | 1.86M | 20.8 / 2497 | 12.1 / 3478 | 8.8 / 2578 |
| gugray magic-eye | 6.09M | 15.1 / 1873 | 12.7 / 1657 | 11.3 / 2698 |
| fujinet atari2600 (4 layers) | 1.78M | over 30 (held) | over 28 (stopped) | 14.7 / 4423 |
| cnes argos (4 layers) | 0.41M | 31-87 on other layouts | - | 3.7 / 3107 |
| jrsteensen ampcd-ddi (4 layers) | 0.15M | 4.0 / 834 | 2.8 / 526 | 2.3 / 695 |
| loredati class-d | 1.14M | 7.3 / 759 | 5.1 / 718 | 4.2 / 629 |
| hasanberkdasar buck | 0.47M | 5.1 / 265 | 3.2 / 249 | 2.4 / 210 |
| kotbenek geiger | 0.33M | 3.5 / 546 | 2.3 / 501 | 1.8 / 363 |
| jrsteensen absis-ale | 0.28M | 2.5 / 363 | 1.8 / 322 | 1.5 / 282 |
| ericmullally power-supply | 0.25M | 2.3 / 584 | 1.7 / 806 | 1.7 / 606 |
| deco025 resonare-p1-tx (4 layers) | 14.7M | ~90 / ~20 h (held) | over 28 (stopped) | over 28 (stopped at 2.7 h) |

deco025 still does not fit: its windows are 1.56M and 3.55-3.68M nodes (74 x 56 mm, 4 layers, 8 sublayers, 14.6M
branches); the 1.56M-node window ran at ~15 GB, a 3.6M-node one passed 28 GB. At 4-7 kB per node a window that size
needs 25-35 GB whatever the node solver: what remains is the number of nodes (a nonuniform raster away from the loop,
with its own convergence evidence), then the linear terms (the second Network for the edge model, COCG vectors).

Over the nine boards main ran: 9.6k -> 9.4k s in all, peak -22 to -62 %. The one-cell blocks cost time where the
edge band is high (more COCG iterations where jw L_p's neighbour coupling dominates): gugray's 132 x 90 mm window
1408 -> 2266 s.

Window memory is now 3.4-6.6 kB per node (19 window solves on 9 boards, `window_bytes` recalibrated: 160 B x (1 + L/2)
x n log2 n, 125-158 measured), of it the LU ~2 kB per node and growing as log n; the rest is linear: the two Networks
(~0.4 kB each), kernel tables (~0.4), blocks (~0.25), Sn (~0.3), COCG vectors and FFT arrays (~1). Rejected on the
captured window: nested dissection (haslam.em.ordering) for Sn, fill -9 %, peak +3 %, time +9 % (on 11 other node
systems of 130k-614k nodes, against SuperLU's minimum degree: fill 0.97-2.06x and higher on 10, order plus factor
time 1.34-3.35x; an earlier ordering of its own for this system, tag `archive/housekeep/saved-em-nd-order` e87faca04, filled
1.5-2.6x on synthetic rasters of 1, 2 and 4 layers); a single-precision
factor, iterations 53 -> 99 (julianschuler); a numba Jacobi V-cycle on the pyamg hierarchy, 28 inner iterations per
call, 2.6x the time, and pyamg's setup alone 4 GB transient.

## Open questions

1. A finer answer for big windows than one coarser pitch: refine only near the cell's own parts (a nested window), or
   a nested-dissection ordering (METIS) that fills less than MMD on these planar node systems.
2. The cloud run's "~7 GB resident board solve" was not reproduced on this host; measure the cloud container's RSS at
   `cell_rows` if it recurs.
3. If the evaluator's memory has to come down, explore an iterative solver whose memory is linear in the node count:
   conjugate gradient (or MINRES/GMRES where the system is not SPD) with a geometric or algebraic multigrid
   preconditioner on the raster, in place of a sparse LU of the whole node system. Direct factorization is the
   limit at board scale, not only in cell windows: the whole-board DC and heat solves of a 4-layer corpus board
   (darexsh, 1576 x 1086 x 4 mesh) peak at 84-88 GB on main. Reordering alone helps little: on synthetic grid Laplacians
   (`/var/tmp/$USER/pr-evidence/mem/synth/`), a geometric nested-dissection ordering against SuperLU's MMD gave
   +43 % fill on one 1000 x 1000 layer, -5 % fill and -37 % factor time on 4 layers of 500 x 700, and MMD alone
   took 74 GB and 27 min at darexsh's size (4 x 1086 x 1576, 3.4 G nonzeros in the factors). What to measure:
   peak RSS, wall time and agreement with the LU result on the large boards. The risk is speed: the circuit solver
   reuses one factorization for many right-hand sides, where an iterative solver pays per solve; block Krylov
   methods, or keeping LU for small systems and switching to the iterative solver only above a size the measurements
   set, are the ways to keep it from being slower.

## Sources

- Runs and scripts: `/var/tmp/$USER/cellmem/` on the shared host: `bin/probe_eval.py` (the probe), `bin/run_probe.sh`,
  `bin/analyze.py`; `base/` (before, 0.0625 and 0.125 mm), `new/` (after, 0.0625 mm), `obd/` (obd-solar: `base-p*`,
  `new-p0.0625`, `memerr*`: budget off under `ulimit -v 14000000`). haslamq owners `cellmem-*`.
- Corpus inputs: the upgraded boards and operating facts of `haslam-baselines/experiments/evaluator-audit/runs12`.
