# Pour models: minimal-partition (soap-film) pours, and pour-damage maps in jc

**Status:** minimal-partition pours did not work; layer-coupled pour-damage maps worked on the physics objective on ab33, and gave no gain on the 213 merit boards.
**First published:** 2026-10-24, commit [014cf29](https://github.com/magnetic-trowel/HaslamPCB/commit/014cf29fb3604d6c15b36cc2295509de7ae3bc56) on branch `claude/keen-wright-mlkjv6` (pours; final [e0a8cab](https://github.com/magnetic-trowel/HaslamPCB/commit/e0a8cabaef167886085dbf28bd5a47fa415e4835)); pour-damage maps [553ae9f](https://github.com/magnetic-trowel/HaslamPCB/commit/553ae9fe88141481bd998d1c9976b4a5952f6538), results [ecaa86a](https://github.com/magnetic-trowel/HaslamPCB/commit/ecaa86a78322c0fdcd1021568a3e29185d6aacfd).

Scope: pours carry power and return current, so their shape and the holes parts punch into them matter; two models: pours drawn as minimal partitions, and first-order pour-damage maps from the pour potential fed into jc. Not here: T11 extremal-length bounds, T12 parametric min-cut splits -> [untested-ideas.md](untested-ideas.md); idea -> [layer-collapse.md](../../ideas/original/layer-collapse.md).
Keys: minimal partition, soap film, Wulff shape, MBO threshold dynamics, Esedoglu–Otto, octagon kernel, R_eff, netcond, `pour_score`, pour-damage map, Dirichlet principle, Thomson principle, energy density σ|∇v|², pjc, pjc2, layer coupling, `pour_w`, `route_w`, `VIA_G`, T4

## Minimal-partition and Wulff pours

**Mechanism** (`collapse_pour/`). Several pour nets sharing a layer: compute the minimal partition of the free area (constant-curvature arcs, 120° triple junctions, 90° at the board edge).
- Multiphase Esedoglu–Otto MBO threshold dynamics: convolve each phase's indicator with a kernel, threshold to the largest. Volume targets met exactly by coordinate ascent on per-phase multipliers. Pads pinned to their net's phase; per-phase allowed masks enforce clearance.
- Kernels: Gaussian (isotropic; Wulff shape = disc) or "octagon": four 1-D Gaussians along 0 / 45 / 90 / 135° (Wulff shape = regular octagon, for 45° copper).
- Written back to KiCad as zone copies with new outlines, refilled, DRC-checked. Scored by whole-net 3-D Laplace resistance (`netcond.py`; pads as terminals, vias conducting between layers): R_eff = 1 / mean(1 / R_ij) over pad pairs.
- Placement term `pour_place.py:pour_score`: ideal-sheet pad-pair resistance [ln(d / a_i) + ln(d / a_j)] / 2π, divided by the free fraction of the band between the pads.

**Results** ([collapse_pour/RESULTS.md](../../../tools/research/collapse_pour/RESULTS.md), [summary-final.md](../../../tools/research/collapse_pour/summary-final.md)):
- Synthetic geometry matches theory: junction angle error 3.3° → 0.45° with grid refinement; octagon Wulff shape reproduced ([synth_results.json](../../../tools/research/collapse_pour/synth_results.json)).
- Real boards (21 pour nets on 6 boards): R_eff vs human pours gmean 1.045 (fill mode), 1.033 (equal area), 1.011 (octagon). Interleaved rails (kobold keyboard, 4-rail inner layer) fail: 17–18 unconnected items vs 0.
- Placement study: full pour R_eff (ratio to human) tracks haslam routed physics at Spearman 0.65; cheap `pour_score` only 0.11. combo's placements give better pours than the human ones (R_eff 0.897×).

**Verdict: did not work.** Perimeter minimization is the wrong objective for conductance: what matters is how close copper comes to the pads that inject current; this led to the damage maps. Not a merit arm.

## Pour-damage maps in jc (T4)

**Mechanism** (`xf_pour/pourmap.py`, `pjc.py`).
- Per pour net, solve the pour potential v once on a 0.4 mm grid: region = zone ∩ board minus foreign halos; pads equipotential terminals; R_eff = 1 / mean(1 / R_ij).
- Dirichlet / Thomson principle: removing copper set S lowers conductance by ≥ ∫_S σ |∇v|². So E = σ |∇v|² is a first-order (lower-bound) damage map: relative increase of the net's pour R_eff per removed 0.1 mm cell.
- A part's damage over all positions = FFT correlation of its mask (foreign-pad halos) with E, like the engine's legal maps.
- **Layer coupling** (`coupled=True`, `pjc2`): one sparse solve per net over all its pour layers; a plated pad is one terminal on all its layers; the net's routed vias link consecutive pour layers with netcond's conductance `VIA_G` · (L − 1) / gap. Covers B.Cu pours fed only through vias, which the per-layer model (`pjc`) cannot.
- In jc: the map enters part best responses (weight `pour_w`) and router cell costs (`route_w`), refreshed every jc iteration (0.02–0.3 s per coupled refresh). K = `pour_w` = `route_w` = 100 mm of wire per 100% increase in pour R, fixed by a dev6 sweep over K ∈ {30, 100, 300} before any ab33 run.

**What we tried.** Gate: 6 phys10 boards, 40 random cut-outs per pour (640 in all), each a real part's foreign-pad halo, vs exact re-solves. Then xf round 3 (fixed engine 4c4330a, ab33 joint tasks, 120 CPU-s, 3 seeds) vs fresh `xf3-base` jc baselines ([eras](README.md#eras-and-caveats)).

**Results** ([xf_pour/RESULTS.md](../../../tools/research/xf_pour/RESULTS.md)):
- Gate: coupled maps pooled ρ ≥ 0.963 on every board, 15 of 16 pours ≥ 0.9; per-layer maps misrank via-fed layers under the coupled truth (ρ 0.04 on paw3395 B.Cu). Maps are lower bounds: median exact / predicted 2.1–3.6×.
- ab33, mean ± sd over 3 seeds; physics phys10 × human; pour R over 23 (board, net) pairs as gmean ratio to the baseline:

| run | legal | clean | completion | fast phys | routed phys | pour R / base (better / worse) |
|---|---|---|---|---|---|---|
| base jc | 1.000 | 0.687 ± 0.017 | 0.935 | 0.96 ± 0.08 | 1.18 ± 0.08 | 1 |
| pjc (per-layer) | 1.000 | 0.697 ± 0.030 | 0.937 | 0.90 ± 0.12 | 1.12 ± 0.07 | 0.939 (11/9) |
| **pjc2 (coupled)** | 1.000 | **0.707 ± 0.046** | 0.936 | **0.88 ± 0.05** | **1.05 ± 0.05** | **0.839** (14/6) |
| base jc_lv_nopol | 0.990 | 0.677 ± 0.035 | 0.942 | 1.92 ± 0.50 | 1.26 ± 0.05 | 1 |
| pjc_lv_nopol | 0.990 | 0.707 ± 0.017 | 0.940 | 2.02 ± 0.55 | 1.15 ± 0.06 | 1.123 (10/9) |
| pjc2_lv_nopol | 1.000 | 0.727 ± 0.000 | 0.939 | 2.46 ± 0.30 | 1.15 ± 0.13 | 0.985 (10/10) |

- pjc2 pour R per seed 0.89 / 0.89 / 0.74 (< 0.9 on every seed); vs human, pour R 1.43× for base jc, 1.20× for pjc2. All 396 attempts ran; DRC error types match the baselines'.

**Verdict: worked on the physics objective on ab33, not confirmed.** pjc2 meets all three pre-set criteria (pour R ≤ 0.9× baseline, lower routed physics, completion held). Caveats: routed-physics gap ~1.6 pooled sd, on 10 boards and 3 seeds; K not re-tuned on the fixed engine; dev6 had only 3 pour pairs. `pjc2_lv_nopol` fails the pour criterion (0.985×) although clean and routed physics improve; per-layer maps fail (0.939×, 1.123×). Merit boards (213, k = 1): `pjc2` ties jc on clean (3 against 2) with slightly more opens (Δlog1p +0.047 [+0.010, +0.090]); pour resistance was not measured there ([merit-213](merit-213.md)). `pjc2_lv_nopol` was pruned.

## Open questions

- A larger pour suite, more seeds, K re-tuned on the fixed engine.

## Code

- [`tools/research/collapse_pour/`](../../../tools/research/collapse_pour/): `mbo.py`, `synth.py`, `geom.py`, `board.py`, `kicad_dump.py`, `netcond.py`, `pour_place.py`, `summarize.py`; `synth_*.json` and `fig/synth.png` are synthetic. Real-board figures not published (third-party boards); `summarize.py` regenerates them.
- [`tools/research/xf_pour/`](../../../tools/research/xf_pour/): `pourmap.py` (`PourMaps`, `solve_stack`), `pjc.py` (`pjc`, `pjc2`, `*_lv_nopol`), `gate.py`, `pour_score.py`, `sweep_table.py`, `runs.sh`, `sweep.sh`. Uses `collapse_pour/netcond.py`.
- Boards named (public corpus in the benchmark manifest; [licences](README.md#boards-and-licences)): olimex dcdc, kobold, xerxes, oasis, bentwire usb-c, pi5-pcie, caffeinated-a, paw3395; per-board numbers are summary data, not geometry.

## Related

[jc.md](jc.md), [jc-extensions.md](jc-extensions.md), [layer-collapse-analysis.md](layer-collapse-analysis.md).
