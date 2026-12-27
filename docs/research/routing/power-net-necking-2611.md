<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-net necking: why current-sized classes were routed at the board minimum, and the per-board policy

Scope: the experiment `power-width` (2026-11-27..29): how the Freerouting bridge drew current-carrying nets at the board
minimum, the arms tried on obd-solar, a corpus testbed and the sprint suites, and the adopted bridge option
`power_boards`. Not here: the obd-solar run that found it -> [power-net-track-width](power-net-track-width.md);
the arms that did not work -> [dead-ends-2611d](../dead-ends-2611d.md) §16-§20; the tools ->
[power_width/README](../../../tools/research/routing/power_width/README.md).
Keys: power_boards, start_necked, automatic_neckdown, neckdown, pin-local neck, necked retry, neckedRouteNets, pin ties, current-sized net class, wide class, power-net width, human-width classes, power-width testbed, sn-pboard

## 1. Mechanism

1. A current-sized class (haslamsynth sizes a class from its nets' current: obd-solar VBAT 3.5 A -> 2.05 mm) is wider
   than the small pads it must enter (0603, SOT-23, 0.4 mm TSSOP). The class-width maze search fails, and the fork
   re-routes the whole connection at `neck_width_um` (the board minimum, 0.127 mm on obd-solar)
   (`AutorouteConnectionRouter.retryConnectionNecked`).
2. The retry adds the net to `neckedRouteNets`; with `autorouter.start_necked` (fork default true) every later
   connection of the net routes at the neck without a class-width search. The pass-loop start also seeds the set from
   any trace narrower than its class, which includes `translate.tie_pins`' 0.05 mm pin ties in every repair run.
3. Freerouting's pin-local neck (`automatic_neckdown`: the maze search narrows only the room at the start and
   destination pin) avoids step 1; the bridge had it off by default (`neckdown`).
4. Power-net width also depends on the other nets: with the pin neck and start_necked off for the wide classes only,
   the power nets stayed narrower than with both on for every net (§3, rows c11/c13 vs c2). Signals and ground necking
   at fine-pitch pins, and not starting necked, leave the power nets room.

## 2. Testbeds and metrics

| Testbed | What | Metrics |
|---|---|---|
| obd-solar route-only | seed-1 placement, tracks stripped, `haslam.route.cli route --time 900`, 3 seeds | width_check (branch current, the design's injections): mm too narrow per net; KiCad DRC |
| obd-solar full recipe | `layout.sh` (restart.py + joint loop + power_copper), 3 seeds | as above + `haslam.excite.evaluate` (0.125 mm cells) and `haslam.intent status`; one evaluator for every arm |
| corpus testbed | 107 route tasks (sprint suites + mech buck/boost/battery-charging/power-distribution) with >= 1 net the human drew wide; each such net gets a class at the human's trunk width | per wide net: length below 0.95 x class width away from pads; hottest-track rise at the human-sized current over the human's wide pad pairs; pair opens; unconnected, DRC, vias |
| sprint | `haslamres sprint`, bridge on the human placement against `control-w48`, seeds 0-1, both suites, boards over 0.5 CPU-h left out | paired unconnected ratio (95 % bootstrap over boards), DRC by type, cp1 (McNemar) |

## 3. Results

obd-solar route-only, mean mm too narrow (3 seeds; c12/c13: 2):

| Arm | VBAT | VBUS | BB_SW2 | unconnected | DRC errors |
|---|---|---|---|---|---|
| c0 old (start_necked on, no pin neck) | 69.0 | 64.8 | 19.3 | 2.7 | 5.3 |
| c2 start_necked off + pin neck, every net (= power_boards on obd-solar) | 17.1 | 8.6 | 31.1 | 2.3 | 6.0 |
| c10 pin neck on wide classes only | 67.7 | 65.4 | 24.2 | 2.5 | 6.0 |
| c11 pin neck + no start_necked on wide classes only | 45.9 | 15.3 | 20.7 | 2.7 | 4.7 |
| c13 start_necked off every net + pin neck on wide classes | 34.5 | 22.0 | 18.0 | 2.5 | 4.0 |

obd-solar full recipe, 3 seeds, one evaluator (fin heat.track + PVOUT converter; status contributions without the
placement-driven T-FB/T-MPPT): old 2016, c2 policy 1179 (-42 %); copper loss term 1121 -> 579; 0 unconnected in both.

Corpus testbed, paired per board and seed against the old behaviour (112 pairs): wide-net length below class width
17.1 % -> 6.0 % (68 board-seeds better, 7 worse); nets whose hottest track rises > 20 C 188 -> 125 of 629; human wide
pad pairs left open 101 -> 69; unconnected x0.89 [0.74, 1.04] (17 better, 11 worse); DRC +0.5 %; vias +4 %.

Sprint, both suites pooled (255-256 pairs on 128 boards):

| Arm | unconnected | ratio [95 %] | DRC | cp1 flips (clean -> 1 open) | verdict |
|---|---|---|---|---|---|
| sn-pinneck (start_necked off + pin neck, every board) | 604 -> 596 | 0.987 [0.899, 1.063] | -1.0 % | 3 / 0 | undecided |
| sn-pinneck-wide (start_necked off + pin neck on wide classes) | 604 -> 592 | 0.980 [0.904, 1.064] | +0.6 % | 4 / 0 | undecided |
| sn-pnwo (pin neck on wide classes) | 604 -> 590 | 0.977 [0.933, 1.004] | +0.1 % | 1 / 1 | in, but no width (c10) |
| sn-pcp (pin neck + no start_necked on wide classes) | 604 -> 582 | 0.964 [0.920, 1.000] | +0.7 % | 1 / 0 | in, half the width (c11) |
| **sn-pboard (power_boards = 1.4)** | **604 -> 577** | **0.955 [0.876, 1.014]** | **-0.8 %** | **1 / 0** | **in** |

1. sn-pboard applied the policy on 35 of 128 boards (a class >= 1.4x the board's narrowest); there unconnected 232 ->
   206, DRC 886 -> 861, 13 board-seeds better, 8 worse. On the other 93 boards the router settings are the control's.
2. Three of sn-pinneck's four clean -> 1-open flips were boards without such a class (einrainerzufall, quantum
   photodetector, yukidama); the remaining one (tomtor, Power 0.5 mm vs Default 0.25 mm) flips in every arm that widens
   its power net: a signal (/A6) loses the room.
3. DRC types: `starved_thermal` 7 -> 16 (sn-pboard), the only type that rose by more than 2; `copper_edge_clearance`
   976 -> 958, `hole_clearance` 217 -> 201.
4. 106 of the 107 testbed boards and obd-solar pass the gate, so the width and physics rows above are the policy's.
5. Every sprint pair was made more than 12 h apart (stored control runs): host load moves results by ~14 % (report
   warning).

## 4. The change

First form (2026-11-30, #198; the one measured in § 3): `haslam.route.bridge` option `power_boards=1.4`. On a board with
a routing class at least that factor wider than its narrowest class, `router_settings` sent
`autorouter.start_necked=false` and `automatic_neckdown=true` (floored at the board's legal minimum, as `--neckdown`);
other boards got exactly the settings they got before. No fork change (control build 37b1a8b).

Form on main since 2026-12-17 (#281): the policy is per net, with no width ratio. `power_boards=True` (default;
`--set power_boards=0` turns it off) sends every net with a planned current, with the width its current needs
(`constraints.current_nets`: drop and heat need of rails, heat need of grounds), as the fork's
`autorouter.current_net_widths_um`. Such a net never starts necked, necks down at pins, and retries a failed connection
at its need before the neck; other nets route as before. Reason for the change: a per-board gate turned the policy off
on boards whose needs lie below the neck, `start_necked` came back, and copper loss doubled on diode663. Measured in
`rcw4-broad` (44 boards x 3 seeds, joint-fixed, against main 04029cd, 2026-12-17): boards clean on any seed 0.977 both,
on seed 0 0.977 -> 0.955 (one board), physics sum 10.85 -> 10.68 per board.

## 5. Measurement hazards met

1. Freerouting slots: every route on the host takes one of `HASLAM_FR_SLOTS` (about 23); 60-70 % of the first corpus
   runs waited for one inside their budget and lost repair rounds (19-31 unconnected instead of 2-3). The testbed jobs
   now wait on a semaphore before their budget; starved runs were discarded and re-run.
2. The evaluator priced every track as infinitely long (IPC-2221): a 0.8 mm pin-entry stub read 200 K in every arm and
   set T-HEAT. Branch `physics/heat-track-fin` prices a narrow run as a fin held at both ends (finite-volume check:
   never below FV; 0.72 K vs 0.56 K FV at 0.8 mm). Main's evaluator also misses the LTC3115-1 converter without
   `gfix-pvout-cell` (PVOUT). Both are separate changes.
3. `power_copper` leaves VBAT and VBUS of obd-solar unwidened: its quiet-net rule (a net is widened only when every
   load current on it is stated) counts them quiet. Fixed on 2026-11-27 (#194): a net is quiet, and left alone, only
   when every load current on it is stated and the loss is under `widen_min_loss_uW`; a current from a prior no longer
   makes a net quiet (`PowerCopper.quiet_nets`).

## Sources

Experiment data: `~/haslam-baselines/experiments/power-width/` (obd-solar, testbed runs, tables) and
`sn-pinneck-*`, `sn-pinneck-wide-*`, `sn-pnwo-*`, `sn-pcp-*`, `sn-pboard-*` (PLAN.md written before each campaign,
REPORT.md, results.csv). Arms' code: [dead-ends-2611d](../dead-ends-2611d.md) §16-§20.
