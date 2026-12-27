<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Lines that never left the workstation (2026-12)

Scope: branches with a measured result that were never pushed and had no page: copper variants of 2026-12-20, the jostle
engine, a stage-search sampler, shrink probes for routed boards. Not here: rail clear, which followed from the copper
variants -> [dead-ends-2612-placer](dead-ends-2612-placer.md#1-rail-clear-other-nets-ripped-out-of-the-rails-corridors-after-routing-rail_clear).
None of the code was reviewed. An interval that holds zero reads "undecided", not "did not work".
Keys: dead ends 2612 local, copper variants, soft-gap tolerance, runs merging, power openings, open_vias, free bends, straps, jostle, jostle.py, jostle_bound, blockers, corpus_bench, stage search sampler, TPE, NSGA-II, hybrid sampler, search_coverage, compact-probe, shrink probe, seam carving, compaction

## 1. Copper variants of the power pass: strip fixes, via openings, bends, straps

**Two undecided, one real but small gain, one dropped; none landed.**

- **Tried**, each on the power-copper pass with `optimization=auto`:
  - strip fixes: copper routed within the tolerance of a soft crosstalk gap counts as holding that gap, so a one-sided
    strip can start from it; and a hump of short width steps settles at the widest level that is long enough;
  - openings: another net's through via moves out of the room a power track could widen into, its tracks' ends dragged along;
  - bends: a free bend of a rail moves to where the widened runs have fewer squares;
  - straps: parallel copper on another layer where a rail stays narrow.
- **Evidence** (`copper_bench/corpus_bench.py`: stored raw Freerouting outputs, method c55ff7cd, 140 corpus boards, one run
  each, no KiCad check; loss summed over boards; 95 % bootstrap intervals over boards, recomputed 2026-12-25):

  | variant | against | rail loss, mW | change | boards lower / higher | tracks breaking a clearance |
  |---|---|---|---|---|---|
  | gap tolerance alone | main | 384.16 -> 383.87 | -0.08 % [-0.28, 0.00] | 1 / 0 | 2788 -> 2788 |
  | both strip fixes | main | 384.16 -> 381.87 | -0.60 % [-1.62, +0.30] | 15 / 11 | 2788 -> 2816 [+15, +43] |
  | openings | main | 384.16 -> 382.93 | -0.32 % [-0.65, -0.11] | 11 / 0 | 2788 -> 2781 [-15, -1] |
  | bends | main | 384.16 -> 383.66 | -0.13 % [-0.32, +0.02] | 11 / 6 | 2788 -> 2730 [-85, -35] |
  | bends | strip fixes | 381.87 -> 381.35 | -0.14 % [-0.35, 0.00] | 8 / 3 | 2816 -> 2748 [-102, -39] |

  Track counts change when a run is split at a width step, so the last column is not a count of new violations. Straps: no
  corpus run; no effect on the two boards tried.
- **What limits rails** (same bench, `jostle_bound.py`, base with both strip fixes): with every other net's tracks and vias
  taken away, loss falls 26.5 % [15.9, 41.5]; with small parts away too, 53.1 % [37.2, 66.6]. On outputs of the full
  pipeline (109 boards): 19.9 % [13.8, 25.1] and 23.3 % [17.7, 28.9]. These are bounds, not reachable gains.
- **Why stopped:** each variant is worth well under 1 %, and the bound lies in the signals and parts beside the rail.
  The work moved on to rail clear.
- **Reopen if:** a rail misses its drop or heat limit and one of these moves would fix it. Judge on routed
  boards with KiCad's check; the openings are the one variant that made no board worse here.
- **Data:** per board in `tools/research/routing/copper_bench/results/variants-2026-12-20.jsonl`.
- **Code:** tags `archive/fix/soft-gap-tol` 73dda4af4d7c1c8fa759abde1d29a21d451fa528 (strip fixes c3bac79ff, `blockers.py`, `jostle_bound.py`),
  `archive/feat/power-openings` f7bc9a3251c45832b96fe76d6c9290ea6bca7fa6, `archive/feat/widen-shift` 2c8b0bdf0defd17c401c3556c2ea988e50598896,
  `archive/tmp/bends-on-fix` 2e60b196a4d7cecbce07affdbc50cfb0cf6212d1, `archive/feat/straps` 1267e347327723b84c50608bffa2dc5d09a7cc7d.

## 2. Jostle: push other nets' copper aside in place

**Little effect on the two boards tried; replaced by rail clear. No corpus run.**

- **Tried:** `route/jostle.py`, called before the via openings. Joints of other nets' tracks and vias beside a power
  track move together away from it, push neighbours along (3 rounds, 16 joints at most) and split long segments into doglegs.
- **Evidence** (session log of 2026-12-20, the bench of section 1 with the via openings on, not rerun):

  | board | rail loss, mW | moves tried / kept | time, s |
  |---|---|---|---|
  | balazsbencs-ardor | 33.19 -> 32.88 (-0.9 %) | 108 / 4 | 16 -> 25 |
  | darexsh-mentoring-board | 12.04 -> 11.89 (-1.2 %) | 251 / 4 | 12 -> 32 |

- **Why stopped:** the blocking signals sit boxed in between rails and vias and have nowhere to shift. Ripping and
  re-routing them (rail clear) gained more on the bench.
- **Reopen if:** a router can shove with the rail's width as an obstacle that grows, so that neighbours are not fixed.
- **Code:** tag `archive/housekeep/saved-jostle` c08f8f09f (uncommitted until 2026-12-25; on top of `feat/power-openings`).

## 3. Stage search: random and hybrid samplers

**Hybrid against TPE: undecided. Random draws: worse than both.**

- **Tried:** `search.py --sampler hybrid`: TPE with an independent random draw after every isqrt(n) guided trials, to protect
  against a bad start; `random` as the yardstick.
- **Evidence** (5 converter cells x 2 seeds, 48 to 64 trials a run; coverage = share of the pooled Pareto front's dominated
  volume; intervals: bootstrap over the 5 cells, computed 2026-12-25):

  | sampler | coverage at the end | worst run | mean over the run |
  |---|---|---|---|
  | hybrid | 0.895 | 0.80 | 0.710 |
  | TPE | 0.892 | 0.68 | 0.707 |
  | random | 0.818 | 0.68 | 0.684 |

  Coverage at the end: hybrid - TPE +0.003 [-0.044, +0.048]; hybrid - random +0.077 [+0.025, +0.129]; TPE - random +0.074
  [+0.035, +0.119]. The NSGA-II arm gave the same numbers as random in every run, so it is no separate evidence (cause not
  checked).
- **Why stopped:** no difference between hybrid and TPE to act on; five cells cannot show a small one.
- **Reopen if:** single bad searches cost real boards. The question is then the worst run (0.80 against 0.68 here, one run
  each), and needs many seeds on few cells.
- **Data:** `tools/research/power/results/stage-samplers-2026-12-20.jsonl`. **Code:** tag `archive/feat/stage-search-hybrid` 98e381b11c4b6ec50d167da1c3c6c65fa13d011f.

## 4. Shrinking a routed board without re-routing (compact-probe)

**Little to gain: typically 2 to 3 % of the area.**

- **Tried:** two probes on finished boards, checked with KiCad's DRC against an unmoved round trip: seam carving (delete a
  free path from side to side) and constraint-graph compaction, the latter also with room kept for pours.
- **Evidence** (216 routed boards, session summary of 2026-12-01; the raw runs were swept, so this was not recomputed):

  | board set | boards | area saved, median | mean | boards at 10 % or more |
  |---|---|---|---|---|
  | human layouts | 83 | 1.8 % | 6.2 % | 16 |
  | our routing, human placement | 73 | 2.2 % | 6.0 % | 14 |
  | our placement and routing | 60 | 3.5 % | 9.6 % | 18 |

  Best passing method per board; a board where none passed counts as 0. Passed: carving 207 of 216, compaction 121, with
  room for pours 137. Most failures were new opens and starved thermals. The large savings come from a few outlines far
  larger than their circuit.
- **Why dead:** once a board is routed, almost every gap is held by a track or a pour. The figures are a lower bound:
  diagonal tracks could not stretch.
- **Reopen if:** the shrink step may re-route. That is another method, and untested.
- **Code:** tag `archive/compact-probe` f755719f8737f500413abbc8b7701b0c70588771 (`tools/research/compact/`).
