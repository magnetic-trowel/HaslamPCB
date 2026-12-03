<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Reply: corpus-combo (selective necks, land balance, physics width verdict)

Status: 2026-12-03, 144 of 147 boards (291 runs; 3 boards still running), updated in place when they finish.
Full tables: `tools/haslamres/experiments/corpus-combo/REPORT.md`; plan, pre-check and sizing: `PLAN.md`, `PRECHECK.md`.

Setup: control-w48's stored bridge outputs (288a499c, seeds 0-1), 147 boards, one job per board; each arm paired with
its own untouched output and scored by the control's scorer (score v14). Arms: power_copper `--mode vector
--vector-out zones` with `--neck all` / `none` / `selective`, and selective then `pad_balance` (fix mode). Code: this
branch (bf563639 chain steps, 93076726 `--measure-all` + corpus_netlist.py + pad_balance_check.py, 536d72f8 report).

## Results (arm vs control, per board mean of seeds, 95 % board bootstrap)

| arm | Δ share_x | cp1 / cpk | clean +/- | completion | DRC | tombstone ratio (Δ/board) | tombstone physics (Δ/board) | boards worse (physics) |
|---|---|---|---|---|---|---|---|---|
| control | 0.443 | 0.503 / 0.510 | - | 0.974 | - | 1,585 | 4,350 | - |
| zones_neck (`--neck all`) | -0.133 [-0.157, -0.110] | = | +0/-0 | 0.975 | equal | 1,606 (+0.07) | 4,353 (+0.01) | 2 |
| zones_pads (`--neck none`) | -0.140 [-0.164, -0.117] | 0.510 / 0.517 | +2/-0 | 0.975 | equal (1 fallback) | **3,201 (+5.66)** | 4,222 (-0.34) | **47** |
| zones_selective | -0.137 [-0.161, -0.114] | = | +0/-0 | 0.975 | equal | **1,424 (-0.58)** | **3,242 (-3.83 [-5.11, -2.76])** | 0 |
| zones_selective_bal | -0.138 [-0.162, -0.115] | = | +0/-0 | 0.975 | equal | 1,450 (-0.45) | 3,269 (-3.70) | 3 |

deficit moves by -0.001 in every arm (zones are not tracks; share_x is the measure that credits them).

## Verdicts

**(a) `--neck selective` as layout.sh's default: yes.** share_x -0.137 vs zones_pads -0.140 (within 0.003; intervals
overlap), tombstone warnings below zones_neck's on both models (ratio 1,424 vs 1,606; physics 3,242 vs 4,353; no board
worse), cp1, cpk, completion and every DRC type equal to zones_neck's. It beats today's default on width and tombstones.

**(b) pad_balance in finish by default: no, not yet.** No cost (cp1, cpk, DRC, validity, share_x, width_check all equal),
and by its own judge it helps: 190 remedies kept on 283 runs, physics warnings 3,367 -> 3,184, copper added 709.5 mm2,
removed 2.5 mm2, 3,155 hazards left. But tombstone_check, the campaign's shared measure, does not confirm it: physics
3,242 -> 3,269, ratio 1,424 -> 1,450 against zones_selective. Where remedies were kept, pad_balance's judge improves and
tombstone_check gets worse (m1geo pi5-artix hat seed 0: 13 remedies, 18 mm2 added; judge 53 -> 40, tombstone_check physics
49 -> 54, ratio 35 -> 44). Two open causes, not separated here: (1) the two judges see different copper (pad_balance
follows tracks outward up to ~16 mm and judges the unrefilled board; tombstone_check judges the refilled board; widening
the light land's track also trips the ratio rule by construction); (2) run-to-run variation of power_copper between the
two arms (each runs its own selective pass; guavtek m2idi: nothing kept, yet 31 -> 33). Next: measure tombstone_check on
pad_balance's own input (the bal arm's pass-0 board) instead of the separate selective arm, and check power_copper's
determinism; then decide.

**(c) Physics vs ipc width verdict: yes, it changes which nets fail, both ways.** Control, 1,030 judged nets on 251
runs (corpus_netlist: the brief's power nets the DC plan gives a current, i_max = 3 x typical; 1,055 of 1,911 power nets
judged): ipc fails 243, physics 229; 93 ipc-only, 79 physics-only; runs failing 136 (ipc) vs 127 (physics).
- Physics-only fails are real problems ipc misses: current density over the fusing limit at short necks the ipc rule
  exempts near pads (pocketbeagle GND 562 A/mm2, bitluni pciesandbox GND 759 A/mm2, doorman U2-VIN 429 A/mm2 and 17.5 C
  over a 10 C limit) and rail drop (arnarg f3-backplane +3.3V 36 / 33 mV, +5V 86 / 50 mV at 0.127 mm).
- Is anything physics passes actually bad? Of the 93 ipc-only fails, 38 are under half of every physics limit
  (e.g. acmo0 pedalboard 7.3 A on 2 mm: 7 C, 104 A/mm2), but **11 pass within 10 % of a limit**: jacktoaster framework
  debug probe VBUS 0.72 A on 0.09 mm, 6.1 mm long, rise 9.96 / 10 C; protolux trellis VBUS 0.97 A on 0.15 mm, 9.81 C;
  jana-marie analog toolkit +3.3VA drop 31.9 / 33 mV; hydroponic controller +5v 47.7 / 50 mV; pocket-reform /AUD_3V3
  30.9 / 33 mV. These are marginal, not wrong, but the physics verdict passes them with no margin while ipc flags them;
  with i_max from class priors x 3 a real board could be over. Suggest a margin (e.g. fail physics at 0.9 of a limit, or
  report "marginal") before it replaces ipc as the gate.

## Corpus answer from the report-only judge (control)

pad_balance's judge on the untouched control, 11,396 small two-terminal parts over 291 runs: physics warnings 4,597,
ratio 1,511; would-be remedies widen 335, patch 440, combo 9, neck 0; 3,813 hazards, 3,749 of them "no neck, widening or
patch within 3 mm brings |dT| to 0.75 x allowed in every model variant", 54 "late land solid in a pour or a through net
and the early land has no track". At the undeclared ramp (3 K/s, J-STD-020's maximum) the judge flags ~40 % of small
parts on human-placed, plainly routed corpus boards; that rate itself deserves a look before it drives defaults.

## Notes

- Sizing from the pre-check: 4 h timeout, 2 GB (peaks < 1 GB), ~17-25 CPU-h estimated, heaviest board 0.28 CPU-h per
  board-run; no board split off. 0 failed jobs, 0 invalid, 1 fallback (zones_pads).
- Width gate netlists: i_max = 3 x the DC plan's typical current (power_copper's current_margin); nets without a plan
  current are not judged; 4 runs had no plan.
- Nothing on main, no PR. Scoring unchanged.
