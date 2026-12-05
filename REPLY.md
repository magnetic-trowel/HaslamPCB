<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# obd-solar re-run 2 on integrate/2611 (8542f4e1): result

Scope: obd-solar through `synth/scripts/pipeline.py` again (3 seeds at 96 x 66 mm, physics, fab), compared with re-run 1
(40667b83, branch `obd-solar-rerun`), plus one extra arm: the best seed's placement re-routed with the rails router and
`haslam.route.power_repair`. Shared bench host, KiCad 10.0.7 container, Freerouting control fork 37b1a8b, default
budget. Friction #93-#102 in [FRICTION.md](tools/research/llm-design/designs/obd-solar/FRICTION.md).

**Verdict:** the new defaults work where they aim: selective necks cut tombstone warnings 21 -> 3 at 0 DRC errors, the
physics width verdict names *why* each net fails, θJB takes ~50 C off U301 Tj. But the board is **not better** than
re-run 1's best: this run's seeds are physically worse (seed spread, #97), the same 6 nets fail width, and U301 Tj still
fails (200-211 C, #100). The **rails arm is the biggest width gain seen on this design** (6 -> 3 failing nets; VBAT drop
851 -> 197 mV after repair) but leaves 1 unconnected VBAT pin pair, so it is not adoptable as is (#102).

## Gates (provisional from layout on: size has no passing outline, #96)

| stage | re-run 1 | re-run 2 | refusal correct? |
|---|---|---|---|
| build | PASS, 10 warnings, 9 waived; Q-1, Q-4 blocking | PASS, 10 warnings, 10 waived; Q-1, Q-4 blocking | - |
| board | PASS 96 x 66 | PASS 96 x 66 | - |
| preflight | PASS (1 WARN) | PASS (1 WARN) | - |
| size | FAIL `not_size`, 97 x 67, DRC 0/0, 7 nets (IPC) | FAIL `not_size`, 97 x 67, DRC 1 starved_thermal, 6 nets (physics) | as a width verdict yes; blocks every later stage (#85, #96) |
| layout | prov. 3 seeds, 0 pass | prov. 3 seeds, 0 pass | yes |
| physics (s2) | complete, hard 1.01 (Tj) | complete, hard 1.97 (Tj + overshoot) | yes |
| warnings (s2) | tombstone x21, dangling x6 | tombstone x3, dangling x5, copper_sliver x1 | yes |
| review | stale REVIEW.md | stale REVIEW.md | yes |
| fab | refused | refused | yes |

## Per seed

| | re-run 1 s2 (best) | re-run 2 s1 | **re-run 2 s2 (picked)** | re-run 2 s3 | rails arm (s2 placement) | **rails + repair** |
|---|---|---|---|---|---|---|
| DRC errors / unconnected | 0 / 0 | 0 / 0 | **0 / 0** | 1 starved_thermal / 0 | 4 starved_thermal / **1** | 2 starved_thermal / **1** |
| nets failing width (physics verdict) | 6 | 6 | **6** | 8 | 3 | **3** |
| tombstone ratio / physics | 21 / 30 | 2 / 25 | **3 / 25** | 4 / 25 | 3 / 27 | 4 / 28 |
| U301 Tj (hard 125 C) | 200 C | 209 C | **211 C** | 208 C | not priced (open) | not priced (open) |
| U301 overshoot (hard 20.5 V) | 4.0 V | 15.0 V | **46.7 V** | 7.5 V | 33.5 V | 33.5 V |
| U301 FB pickup (10 mV) | 83 mV | 753 mV | **319 mV** | 765 mV | 1.10 V | 1.04 V |
| U201 FB pickup (12.1 mV) | 5.5 mV | 9.2 mV | **39 mV** | 0.9 mV | 54 mV | 67 mV |
| VBUS drop T-DROP (150 mV) | 90 mV | 55 mV | **200 mV** | 64 mV | not priced | not priced |
| copper loss | 0.76 W | 1.07 W | **1.10 W** | 2.10 W | not priced | not priced |
| hard / limit / cost tiers | 0.60 / 1053 / 766 | 0.67 / 2536 / 1077 | **1.97 / 1917 / 1099** | 0.66 / 2688 / 2106 | incomplete | incomplete |

Re-run 1's s2 is re-scored here with this branch's evaluator and intent (only Tj changed: 251 -> 200 C). Hottest track
T-HEAT reads 199.6 K on every complete board (saturated, #90).

## Width, physics verdict per failing net (drop mV of allowed / hottest rise C of 10 / J A/mm2 of 280, x 0.9 margin)

| net | re-run 1 s2 | **re-run 2 s2** | rails arm | rails + repair | blocker |
|---|---|---|---|---|---|
| VBAT (3.5 A) | 201/126, 75 C, 787 | **851/126, 412 C, 787** | 521/126, 109 C, 413 | 197/126, 108 C, 413 | router (long 0.127 mm runs); rails + repair nearly there |
| VBUS (2 A) | 66/75, 37 C, 450 | **232/75, 79 C, 450** | pass (26, 4 C, 225) | pass | router: fixed by rails arm |
| OBD_RAW (3.5 A) | 60/270, 59 C, 787 | **130/270, 202 C, 787** | pass (10, 6 C) | pass | router: fixed by rails arm |
| CHG_OUT (0.8 A) | 106/135, 20 C | **62/135, 18 C** | pass (44, 5 C) | pass | router: fixed by rails arm |
| BB_SW1 (3 A) | 37 C, 675 | **59 C, 675** | 57 C, 675 | 57 C, 675 | **pads**: 0.127 mm entry into U301 pins; a pin-width entry is still ~286 > 252 A/mm2 (#101) |
| BB_SW2 (3 A) | 278 C, 675 | **246 C, 675** | 246 C, 675 | 246 C, 675 | pads (density) + a 6.3 mm 0.127 mm stretch neither router changes (#101) |
| PV_IN, CHG_CS | pass | pass (s1, s3 fail heat 13 C) | pass | pass | - |

power_repair: 4 tries, 1 kept (push C104 off VBAT's corridor: neck 91.6 -> 47.3 mm, failing nets 3 -> 3, VBAT drop
521 -> 197 mV); the other three (face VBAT's partner, push L301 twice) raised shorting / solder_mask_bridge / hole
clearance errors and were undone. Hot loops unchanged.

## Wall time (s)

| stage | re-run 1 | re-run 2 |
|---|---|---|
| build / board | 107 / 11 | 107 / 7 |
| preflight | 335 | 147-272 (ran 3 x: requeued, #93) |
| size (1 attempt) | 1623 | 3212 |
| layout per seed | 2294 / 3150 / 4458 | 4636 / 2407 / 3414 (each lost 18-31 min to a requeue first) |
| physics | 580 | 1195 |
| rails arm / repair | - | 1074 / 649 |

## Commits on obd-solar-rerun-2 (one per fix)

- 959089aa power_width_bench: kicad-cli through `haslam.route.drc.kicad_cli` (#94)
- 7918c707 pipeline: provisional seed ranked by the width gate's physics verdict (#95)
- 77ce97cf layout.sh: says when the width gate cannot run (#99)

## What to improve next (ranked)

1. **Rails router in the recipe** (#102): rails_whole+rwr+z as a layout.sh option with a last-mile join for its opens
   and the default recipe as the fallback when DRC is worse. It fixed 3 of 6 nets here; repair then brought VBAT within
   1.6x of its drop limit. Then the bench's 3-seed `hp+rwrz+rep` on obd_u301.
2. **Pick the seed by physics** (#97): run the evaluation on every routed seed and choose by its tiers after DRC; the
   seed spread (hard 0.60-1.97, overshoot 4-47 V) is larger than any change measured in these two re-runs.
3. **Switch nodes at U301** (#101): the density check fails at the pin entries whatever the router does; judge the
   pad-entry piece against the pad's cross-section (or exempt in-pad length), and find why BB_SW2's 6.3 mm stays at the
   minimum.
4. **U301 Tj model/data** (#100): 200-211 C on every board vs 118 C by the build's calc; layout cannot move it.
5. **One tombstone judge** (#98): the gate's ratio judge and the physics judge disagree 3 vs 25.
6. **Queue**: memory grants from measured peaks and resumable layout jobs (#93); size `not_size` should not block layout
   (#85, #96).
