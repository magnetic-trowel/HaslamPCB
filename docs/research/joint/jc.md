# Joint layer collapse by continuation (jc), its predecessor negotiate, and jc2

**Status:** jc worked on ab33 (best pnr family) and lost to the haslam line on the 213 merit boards; negotiate partial; jc2 undecided (tie with jc on the merit boards).
**First published:** 2026-10-24, commit [e55d880](https://github.com/magnetic-trowel/HaslamPCB/commit/e55d880d62b400dafeda64c771d763fedf44f1ca) on branch `claude/keen-wright-mlkjv6` (results [0d4b7e9](https://github.com/magnetic-trowel/HaslamPCB/commit/0d4b7e94061b3ca99bc19a76658eb0e8d0363677); idea doc [1a36bd0](https://github.com/magnetic-trowel/HaslamPCB/commit/1a36bd0caa665eacade6cf757d6e4521db492cb8); negotiate [44831ff](https://github.com/magnetic-trowel/HaslamPCB/commit/44831ff3f802b1758b9c1299e0ae0b212d581f9a); jc2 [7c80c05](https://github.com/magnetic-trowel/HaslamPCB/commit/7c80c052c3007e04658122c452002e256c0399b0), results [36270e7](https://github.com/magnetic-trowel/HaslamPCB/commit/36270e7711003e2565fd4cb3b172f1bacf624d1d)).

Scope: start with every part at its own optimum and every net routed alone (overlaps allowed), then raise one price β on shared space so parts and wires both move apart until the board is legal. Not here: extensions on top of jc -> [jc-extensions.md](jc-extensions.md); pour-damage maps in jc -> [pour-models.md](pour-models.md#pour-damage-maps-in-jc-t4); haslam's own joint loop -> [haslam-joint-loop.md](haslam-joint-loop.md).
Keys: jc, joint layer collapse, continuation, β schedule, lift, collapse iteration, cached-FFT best response, restarts, jc_lv, jc_full, jc_frozen, jc_nopol, jc_lv_nopol, joint vs frozen, negotiate, jc2, jc2_fix, jc2_fixmp_lv, `legal_first`, `via_beta`, idea 1

## Predecessor: negotiate (idea 1, PathFinder generalized)

**Mechanism** (`methods.py:negotiate`). Parts start at their HPWL optimum, overlapping freely. Each round: wires re-route under present and history prices (PathFinder); each part best-responds to HPWL + priced courtyard overlap + priced foreign-wire cells under its pads + courtyard history; prices rise until parts are legal.

**Results** (v5, ab33, seed 0, [drc-v5-ab33.md](../../../tools/research/pnr/results/drc-v5-ab33.md)): legal 0.818, clean 0.545, completion **0.897** (best single method of v5; `seq` 0.788 / 0.545 / 0.863), length 3708 vs 3327 mm (+11%); place physics 1.89×, routed 1.40× human.

**Verdict: partial.** If wire prices only grow, parts flee wires and the layout inflates; prices must decay where there is no conflict. jc keeps the shared price but drives it by a schedule. Merit arm.

## jc

**Mechanism** (`collapse_joint/jc.py`). One coupling β, one currency (cells of wire).
- **Lift (β = 0).** Every part at its own HPWL + 2 · physics optimum (overlaps allowed); every net routed alone.
- **Collapse iteration.** (a) Every net re-routes with PathFinder, present cost β + history. (b) Every part jumps to its whole-board argmin over XY and 4 rotations of HPWL/g + 2 · Δphysics/g + β · (1 + history) · (keep-out overlap + foreign route cells under its pads + hole / cut-out conflicts), g = grid pitch. Cached-FFT engine: a best response in ~11 FFTs (15× cheaper than `Kit.overlap_map`). Pin tension (weight 0.3) only from β ≥ 1 (earlier it inflated HPWL 30%).
- **Schedule.** β₀ = 0.05, × 1.35 per iteration, × 1.15 extra while conflict stalls, paced to reach β = 60 within the run budget; cap 500.
- **End.** Nearest legal pose (legal map + hole / cut-out checks, eviction), then PathFinder + legalize.
- **Restarts.** A continuation legalizes at median β 2.3 (~10 iterations), so ~85% of the budget repeats it with new random orders; best by routed cost + 2 · physics kept.
- **Variants.** `jc`: + 15% `anneal_phys` polish; `jc_lv`: `phys_w` = 0; `jc_full`: restarts also judged by 5 · routed physics (`RoutedPhys`); `jc_frozen` (control): parts legalized after the lift, then frozen; `jc_nopol`: no polish.
- Failed: additive part history (poisons the best area); a 2 mm trust region (0–10% worse).

**Results.** v5, ab33, place tasks, **seed 0** ([collapse_joint/RESULTS.md](../../../tools/research/collapse_joint/RESULTS.md); length over 22 boards; physics × human on phys10):

| run | legal | clean | completion | length mm | vias | fast phys | routed phys |
|---|---|---|---|---|---|---|---|
| seq | 0.788 | 0.545 | 0.863 | 3386 | 60 | 4.05 | 1.39 |
| negotiate | 0.818 | 0.545 | 0.897 | 3749 | 58 | 1.89 | 1.40 |
| combo | 0.848 | 0.636 | 0.897 | 2943 | 25 | 1.03 | 1.13 |
| **jc** | **0.879** | **0.667** | 0.897 | 2977 | 42 | **0.82** | 1.05 |
| jc_nopol | 0.879 | 0.606 | 0.893 | 2928 | 48 | 0.86 | 1.00 |
| jc_lv_nopol | 0.879 | 0.667 | 0.897 | 3045 | 48 | 2.05 | 1.29 |
| jc_frozen (control) | 0.879 | 0.485 | 0.892 | 4684 | 117 | 1.08 | 1.04 |
| jc_full (phys10 only) | 8/10 | 4/10 | 0.943 | — | — | 0.84 | **0.80** |

- **Joint vs frozen** (same lift, schedule, restarts, router; no polish in either): joint shorter on **24 of 24** boards (gmean **0.52×**), 59% fewer vias, clean 0.606 vs 0.485: direct evidence that placement and routing cannot be done separately.
- Restarts carry much of the gain: the first continuation is best on only 6 of 31 boards; the best is 15% cheaper (median).
- Conflict-price (wire-history) maps locate obstructions (dense pin rows, cut-outs); their density predicts failure: median 4.3 / mm² on incomplete vs 0.18 on complete boards (Mann–Whitney p = 0.046, n = 31).
- `jc_full` beats human routed physics on 8 of 10 boards, but open hops (priced as straight strips) flatter it; jc leaves more open hops (mean 1.3 vs 0.5 for combo); with no open hop jc's routed physics is 1.27 vs combo 1.22, roughly a tie.

v7, joint tasks, engine v6.3, 3 seeds, **partial** (jc 88, jc_lv 94 of 99 attempts; no v7 physics score); 24 boards with all 3 seeds ([v7-baselines.md](../../../tools/research/pnr/results/v7-baselines.md)):

| arm | legal | clean | completion | length mm (16 boards) | vias |
|---|---|---|---|---|---|
| seq | 0.917 | 0.583 ± 0.042 | 0.899 | 2593 | 60.7 |
| combo | 0.944 | 0.653 ± 0.062 | 0.932 | 2283 | 29.0 |
| jc_lv | **0.986** | **0.722 ± 0.021** | 0.928 | 2344 | 41.0 |
| jc | **0.986** | 0.694 ± 0.062 | 0.932 | 2351 | 43.7 |

xf3 jc baselines (fixed engine 4c4330a, all 33 boards, 3 seeds): rows "base jc" in [pour-models.md](pour-models.md#pour-damage-maps-in-jc-t4) and [jc-extensions.md](jc-extensions.md#min-plus-best-response-maps-t1).

**Verdict: worked (best family).** Best legality and clean rate in both eras, best fast physics in v5. Caveats: v5 is one seed; v7 clean gains over `combo` within seed noise and the jc runs incomplete; more vias than combo (+70% v5, +50% v7); weaker on large B boards; `RoutedPhys` time (`jc_full`) outside the CPU clock. Bugs found later are fixed in jc2. Merit arm finished: `jc` (`jc_lv`, `jc_full` pruned); result → [below](#jc-on-the-213-board-merit-suite-2026-10-2930).

## jc2: jc hardened

**Diagnosis** (logs on 5 boards; [BUGS.md](../../../tools/research/collapse_joint/BUGS.md)):
- Vias appear late, at β > 1 once parts stop moving, when the router hops layers instead of detouring.
- Open hops come from the end phase: jc threw away a fully routed but slightly conflicting state and re-negotiated from scratch (0 → 8–10 open connections on paw3395); a second unguarded PathFinder could drop more.
- The schedule burned budget at β = 500 with flat conflict; restarts ranked without regard to legality.
- On large boards only 2 continuations fit, so the polish got ~43% of the budget, not 15%.

**Mechanism** (`collapse_joint/jc2.py`, jc subclass with switches):
- `engine`: drop jc's own hole / cut-out terms, which engine v6 already stamps (double counting);
- `guard`: keep the better of before / after for the end-phase PathFinder retry and the polish;
- `legal_first`: illegal parts add 1e6 to a restart's cost;
- `stall=4`: stop a continuation after 4 flat iterations at β_max;
- `complete`: renegotiate each open net with its bounding-box neighbours, then `repair_phys`;
- `via_beta`: via price × (1 + ln(1 + β));
- `clean`: hard re-route of via nets and their via neighbours at 8 mm per via;
- `minplus_w=0.5` from β ≥ 1 ([min-plus maps](jc-extensions.md#min-plus-best-response-maps-t1)).
- Rejected in screening: perturbed restarts, `fill`, `via_part`, `end_alt`.
- Final arms: `jc2_fix` = guard + legal_first + stall + complete + via_beta + clean (physics objective); `jc2_fixmp_lv` = same + late min-plus, `phys_w` = 0.

**Results** (v7, engine v6.3, 120 CPU-s, paired on attempts every arm finished; **stopped at 61 (physics) and 62 (lv) of 99 attempts; no physics scoring**; [RESULTS-jc2.md](../../../tools/research/collapse_joint/RESULTS-jc2.md)):

| run | legal | clean (seeds) | completion | open conn. | length mm | vias |
|---|---|---|---|---|---|---|
| jc | 0.984 | 0.557 (.62/.55/.50) | 0.906 | 154 | 8882 | 245 |
| **jc2_fix** | 0.934 | **0.623** (.71/.55/.60) | **0.917** | **138** | 8872 | **204 (−17%)** |
| jc_lv | 0.984 | 0.613 (.62/.62/.60) | 0.907 | 151 | 8624 | 205 |
| **jc2_fixmp_lv** | **1.000** | 0.613 (.67/.52/.65) | **0.928** | **120** | **8325 (−3.5%)** | **143 (−30%)** |

- jc2_fix's lower legality comes from the 5 boards engine v6.4 changes; on the 28-board subset legal is 0.981 for both.
- 5-board devB screen (1 seed): the fix stack does not hurt routed physics (1.14 vs jc 1.23); min-plus does (1.54).

**Verdict: undecided; ties jc on the merit boards.** A cleanup of jc, not a new method: fewer vias and open connections, equal length, clean within seed spread; most of the gain from end-phase bug fixes. Merit arm finished: `jc2_fix` (`jc2_fixmp_lv` pruned).

## jc on the 213-board merit suite (2026-10-29/30)
Full table, setup and limits: [merit-213](merit-213.md). The v5 headline (legal 0.879, clean 0.667, physics 0.82× human) is one seed on 33 boards, and 0.82 is fast physics; routed physics there was 1.05.

- jc cp1 0.225, staged 0.291, joint loop 0.305; jc loses to staged 2 against 16 boards (p 0.0013).
- By split: B jc 0.375, staged and joint loop 0.458; C jc 0.087, joint loop 0.175, staged 0.151.
- jc2_fix against jc: 2 boards won, 1 lost; opens Δlog1p −0.015 [−0.059, +0.026]: a tie.
- Physics: no advantage over the haslam line (jc vs joint loop lower on 19 boards, higher on 25; vs staged 24 and 21). An earlier version of this page gave module ratios to human of 0.47 (jc), 0.87 and 1.19; the stored results do not reproduce them.
- jc2_fix's placement routed by the haslam bridge (tag `archive/hybrid-pnr-kae`): cp1 0.258, completion 0.786, 21 boards without output: below the bridge on the human placement (0.268, 0.927).
- `pnr route_only` costs 7 CPU-h for 213 boards against the bridge's 107 and leaves more opens (3,112 against 1,728 on the 197 boards both finished; 2 boards won, 19 lost).

**Verdict:** jc's lead on ab33 does not carry over to the merit boards; not worth porting into `haslam` [C].

## Open questions

None worth running while the family trails the haslam line. The v7 baselines (88 and 94 of 99 attempts) and jc2 (61–62 of 99) were never finished or scored for physics.

## Code

- [`tools/research/collapse_joint/jc.py`](../../../tools/research/collapse_joint/jc.py) (`jc`, `jc_lv`, `jc_full`, `jc_frozen`, `jc_nopol`, `jc_lv_nopol`), [`jc2.py`](../../../tools/research/collapse_joint/jc2.py), `agg3.py` (3-seed aggregation), [`score_final.md`](../../../tools/research/collapse_joint/score_final.md). Obstruction-map figures not published (third-party boards).
- `negotiate`: [`tools/research/pnr/methods.py`](../../../tools/research/pnr/methods.py).
- Run: `run.py tools/research/collapse_joint/jc.py:jc IN OUT --budget 120 --seed N`; drivers in [`pnr/scripts/`](../../../tools/research/pnr/scripts/) (`jc-seeds.sh`).

## Related

[jc-extensions.md](jc-extensions.md), [pour-models.md](pour-models.md), [layer-collapse-analysis.md](layer-collapse-analysis.md), [combo.md](combo.md), idea: [layer-collapse.md](../../ideas/original/layer-collapse.md).
