<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# obd-solar re-run on integrate/2611 (40667b83): result

Scope: the obd-solar design taken through `synth/scripts/pipeline.py` again on integrate/2611, on the shared
bench host (KiCad 10.0.7 container, Freerouting fork 37b1a8b), compared with the first run (obd-solar-e2e, KiCad 10.0.8,
fork 06d2686; numbers from `designs/obd-solar/handoff/README.md` and FRICTION.md #31, #47, #62, #66, #75).
Friction entries #80-#92 are in [FRICTION.md](FRICTION.md) (numbered #78-#90 on branch obd-solar-rerun, renumbered here).

**Verdict:** the pipeline is easier to run (venvs, gates, board finishing; physics 2.4x faster) and the board is clearly
better: 0 DRC errors, VBUS drop within its limit, about half the copper loss, FB pickup 7x lower, and the U301 overshoot
(a hard limit) now passes. It is **not fabricable yet**: 6 nets are still too narrow on the best seed (11 mm of VBAT,
26 mm of CHG_OUT), U301 Tj fails on a thermal class prior (#89), and the review and two blocking questions are open.

## Comparison

Width gate: mm of track too narrow per net (branch-current gate, IPC-2221, 10 C rise). The first run's routed board had no
copper post-pass; its zones-into-pads variant is the like-for-like reference for the re-run's boards (same post-pass).

| | first run routed-s1 | first run zones-into-pads | re-run size attempt 97x67 | re-run s1 | **re-run s2 (best)** | re-run s3 |
|---|---|---|---|---|---|---|
| VBAT | 64.2 | 41.0 | 20.9 | 3.8 | **11.4** | 23.2 |
| VBUS | 18.9 | 8.9 | 23.5 | 3.1 | **5.6** | 0.2 |
| CHG_OUT | 40.0 | 4.1 | 36.4 | 12.3 | **25.5** | 60.7 |
| BB_SW1 | 5.0 | — | 17.1 | 2.2 | **pass** | pass |
| BB_SW2 | 25.7 | — | 8.4 | 6.6 | **15.4** | 5.6 |
| OBD_RAW | 6.6 | — | pass | pass | **0.3** | pass |
| other nets failing | — | — | CHG_CS 12.1, PV_IN 14.6 | CHG_CS, SW_CHG, PV_IN, GND | **CHG_CS 5.2** | CHG_CS, PV_IN |
| nets too narrow | 6 | — | 7 | 9 | **6** | 6 |
| DRC errors | 4 starved_thermal | 3 starved_thermal | 0 | 1 starved_thermal | **0** | 2 starved_thermal |
| unconnected | 0 | 0 | 0 | 0 | **0** | 0 |
| DRC warnings | 186 (silk 170, dangling 12, lib 4) | 183 | — | 17 | **13** (silk 7, dangling 6) | 10 |
| tombstone_risk | 1 | 14 | — | — | **21** | — |

("—" = not measured or not reported for that board.)

Physics (U301 / VBUS terms). "Then" = the first run's own evaluation; "now" = the same board re-scored with this branch's
evaluator under the re-run's intent file (#89), so the last three columns compare boards, not evaluators.

| | routed-s1 then | routed-s1 now | zones-into-pads now | **re-run s2** |
|---|---|---|---|---|
| hottest track (limit 20 K) | 199.6 K | 199.6 K | 199.6 K | **199.6 K** (saturates, #90) |
| VBUS drop (limit 150 mV) | 266 mV | 270 mV | 165 mV | **90 mV** (pass) |
| U301 Tj (hard, 125 C) | 185 C | 261 C | 251 C | **251 C** (class prior, #89) |
| U301 FB pickup (limit 10-12 mV) | 259 mV | 613 mV | 491 mV | **83 mV** |
| U301 overshoot (hard, 20.5 V) | 15.3 V | 40.8 V | 29.0 V | **4.0 V** (pass) |
| copper loss | 1.76 W | 1.83 W | 1.41 W | **0.76 W** |
| hard / limit / cost tiers | — | 2.08 / 2512 / 1837 | 1.42 / 1943 / 1415 | **1.01 / 1053 / 766** |

Wall time per stage (this run: the stage log and each seed's `eval/timing.tsv`; layout at the default budget, 2759 counted
s, 4 attempts in parallel; the first run used HASLAM_TIME 1200 and still took > 2 h per seed, #33):

| stage | first run | re-run |
|---|---|---|
| build | — | 107 s |
| board | — | 11 s |
| preflight (--probe) | — | 335 s |
| size (1 attempt) | stopped after 1 attempt, by hand (#47) | 1623 s, stopped by itself |
| layout per seed | > 2 h on 4 cores (#33) | 2294 / 3150 / 4458 s (place-and-route 2162-4358 s of it) |
| physics | 23 min (#62) | 580 s (9.7 min) |
| warnings, review, fab | — | seconds each |

Tokens (rough, my own estimate from turns, not measured): setup and its two fixes ~60 k; tests ~25 k; build, board,
preflight ~15 k; size ~10 k; layout ~25 k; physics plus re-scoring the first run's boards ~40 k; warnings, review, fab and
their two fixes ~30 k; friction log and this file ~40 k; plus re-reads at each queue wake-up. The first run's log puts part
selection at ~40 % of its tokens (#10) and its independent review at ~250 k (#53); neither was repeated here (parts
unchanged; the review is open).

## Gate verdicts

| stage | result | refusal correct? |
|---|---|---|
| build | PASS (0 errors, 10 warnings, 9 waived; ERC 0; netlist identical); BLOCKING Q-1, Q-4 open | — (new warnings: U401/U202 on supply priors; standby max 18.8 uA > 15 uA) |
| board | PASS 96 x 66 mm | — |
| preflight | PASS (0 FAIL, 1 WARN: U401 supply on a class prior) | — |
| size | FAIL: no passing outline; stopped after 1 attempt, `not_size` | correct as a width verdict, but it blocks every later stage (#85) |
| layout | refused (size); ran `--provisional`: 3/3 seeds, 0 passing DRC and width | correct |
| physics | provisional FAIL: complete, 1 hard violation (U301 Tj) | correct on its inputs; the input is a class prior (#89) |
| warnings | provisional FAIL: tombstone_risk x21, track_dangling x6 unacknowledged | correct (#91) |
| review | FAIL: design.py and parts.py committed after REVIEW.md | correct (now for the right reason, #86) |
| fab | refused (earlier gates; never provisional; Q-1, Q-4 blocking) | correct |

## Test suite (through haslamq)

haslam (159 files): all pass but `tests/test_place_pipeline.py::test_severity_ladder_falls_back_to_level_c_when_strict_cannot_fit`,
which **fails the same way on origin/main** (8a0f51e1): the placer stays `strict` (`place(time_s=30)`, likely
load-dependent, #92). One 10-file chunk hit its 90-min limit on a loaded host; split per file, all 268 tests pass.
bench/tests 275 passed; synth tests 161 passed, 9 skipped; tools/haslamres (separate pytest call) 183 passed, 1 skipped.
After the fixes here: bench/tests/test_setup.py 13 passed, synth tests/test_pipeline_scripts.py 13 passed.

## Commits on this branch (one per tooling fix)

- 942176b9 setup.sh keeps env.sh lines it does not manage (#80)
- 088eb488 doctor identifies the pinned fork by its VERSION commit (#82)
- 01003c7b provisional stages use the least bad seed (#84)
- d0e35407 review gate judges freshness by commit time (#86)
- 97e61ee8 a stage re-reads status.json before recording (#88)

## What I would change next

1. **U301 thermal fact** (#89): state θJA/θJB for U301 (and U201) on the part cards; haslamsynth warns when a cell IC sits
   on a thermal class prior. Until then the hard tier fails on every board and hides real Tj differences.
2. **Width: the router, not the post-pass.** s2 still has 11 mm of VBAT and 26 mm of CHG_OUT at 0.127 mm, and seeds vary
   5x (CHG_OUT 12-61 mm). FRICTION #47's router change (route at class width, neck only near pads) is still the blocking
   item; the smoke A/B (#72: VBUS 39 -> 0.4 mm with `bridge.neckdown=1`) is worth a proper experiment.
3. **Tombstones from zones-into-pads** (#91): thermal or matched connections on the small parts tombstone_check flags.
4. **Size gate on `not_size`** (#85): let layout run at the start outline instead of blocking every later stage.
5. **T-HEAT that ranks boards** (#90): length-weighted or neck-aware, so the objective sees 64 mm vs 11 mm of narrow VBAT.
6. **Queue forecast cap** (#87), so a 50 h forecast cannot park a 2 h result for a day and a half.
7. Then an independent review of the current design.py/parts.py, and answers to Q-1 (OBD plug drawing) and Q-4 (STM32
   stop-mode current), which fab needs.
