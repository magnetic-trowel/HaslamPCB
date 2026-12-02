<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-width router harness (`power_width_bench`)

Scope: a small, fast A/B harness for power-net track width in haslam's router: four fixed-placement 2-layer boards
with current-sized net classes, a runner that routes one arm x board x seed and scores the re-opened board, a report,
and the baseline table. Not here: the mechanism and corpus results ->
[power-net-track-width](../../../../docs/research/routing/power-net-track-width.md) (W2 router, W9 metric, W10
post-passes); the bridge -> `haslam/src/haslam/route/bridge.py`.
Keys: power_width_bench, power width harness, rails_first, rewiden, corridor, haslam_arms, track width A/B, share_neck, neck_mm, classmin, neckdown arm, start_necked,
buck_tssop, ldo_sot23, dense_cross, obd_u301

Made 2026-12-02 on branch `width/router-harness` (from `integrate/2611`), KiCad 10.0.8, Freerouting fork 06d2686.

## Boards (`boards/`, made by `make_boards.py`)

| Board | Parts | Power classes (width mm) | Small pads the class meets | Pour |
|---|---|---|---|---|
| `buck_tssop` | 16: TSSOP-20 + EP buck, 2 x 1206 in, SWPA8040 L, 2 x 1206 out, 2 headers, 0603 R/C | VIN 1.5, SW 2.0, VOUT 2.0, GND 1.5 | TSSOP pins 0.40 x 1.475, 0603 0.80 | GND, B.Cu |
| `ldo_sot23` | 12: SOT-23-5 LDO, 0805 in/out, six 0402 on VOUT, 0402 EN pull-up, 2 headers | VIN / VOUT / GND 1.0 | SOT-23 pins 0.60, 0402 0.56 | none |
| `dense_cross` | 20: `buck_tssop` + QFN-32 (0.5 mm) MCU on VOUT below it, 2 x 0402, 1x10 header above the power path | as `buck_tssop` | + QFN pins 0.25 | none |
| `obd_u301` | 19: obd-solar U301 (LTC3115-1, FE20) stage cropped from `handoff/routed-s1` at its routed positions, + VBAT in / VBUS out headers | obd-solar's own: VBAT / GND 2.05, SW1 / SW2 1.4, VBUS 0.8 | FE20 pins 0.40, 0603 | GND, B.Cu |

1. Rules: obd-solar's JLC board setup (min track 0.127, clearance 0.15, via 0.5 / 0.3) and fab rules (`.kicad_dru`,
   `haslam dru-check` clean); power classes clearance 0.2 mm, via 0.8 / 0.4; Default 0.2 mm wide, 0.15 clearance.
   `obd_u301` keeps obd-solar's `.kicad_pro` and `.kicad_dru` unchanged except `lib_footprint_*` severities (ignored
   on every board: its custom LTC footprint has no library table here).
2. Placement is fixed and courtyard-legal (`make_boards.py` checks it with `kicad-cli pcb drc`), with room for class-width
   copper between parts; only the pad entries are too small for the class. `baseline` routes every board complete
   with 0 DRC errors.
3. Beside each board: `netlist.json` (haslamsynth's shape: nets with `i_max`, `board.trace_rise_c` 10 C) for
   `width_check.py`, and `injections.json` (DC path, `{net: {"REF.PAD": A}}`). i_max: buck VIN 2.5, SW / VOUT / GND
   3.0 A (IPC-2221 need 1.0-1.4 mm); LDO 1.0 A; obd_u301 obd-solar's (VBAT 3.5, SW 3.0, VBUS 2.0, GND 4 A).
4. Regenerate: `/usr/bin/python3 make_boards.py` (KiCad's Python; deterministic apart from KiCad's uuids).

## Running

```bash
H=tools/research/routing/power_width_bench
PYTHONPATH=haslam/src haslam/.venv/bin/python $H/run_arm.py baseline buck_tssop 1         # one run
PYTHONPATH=haslam/src haslam/.venv/bin/python $H/run_arm.py --all -j 2 [--arms a,b]      # every arm x board x seeds 1-3
python3 $H/report.py [--markdown]
```

1. `run_arm.py` sets HASLAM_HOME, KICAD10_* and HASLAM_BRIDGE_FREEROUTING (the fork 06d2686) when unset,
   PYTHONHASHSEED=0 and one worker. Finished runs are skipped (`--force` re-runs). Each run of `-j 2` runs one
   Freerouting at a time.
2. Per run, in `results/<arm>/<board>/s<seed>/`: `in/` (the copy the arm routes), `board.kicad_pcb` (the arm's
   output, refilled and saved by `kicad-cli pcb drc --refill-zones --save-board`, with the board's own `.kicad_pro`
   / `.kicad_dru` beside it), `drc.json`, `width.json` (width_check), `metrics.json`, `log.txt`. Only `metrics.json`
   is committed.
3. Measures (`metrics.json`; power net = class >= 1.2 x Default width, >= 2 pads):
   - `neck_mm`: track length narrower than 0.95 x the net's class width, beyond 1 mm of every same-net pad and outside
     a same-net zone outline on its layer (the numerator of width_human's `share_neck`, `--ref class`): the too-narrow
     length a router could have drawn at class width.
   - `share_neck` = `neck_mm` / length beyond the 1 mm pad reach; `deficit`: width_human's missing-width share
     (Σ L·max(0, 1 − w/w_class) / routed length, all length).
   - `narrow_mm`: length below class anywhere (pad entries included).
   - `unrouted`: DRC `unconnected_items`; DRC errors and warnings by type (`--severity-all`, error severity counted).
   - width_check: failing nets and `short_mm` per net (IPC-2221 at 10 C, branch currents from `injections.json`).
   - `start_necked`: the fork's count of connections routed at the neck from the start (from the bridge's report).

## Adding an arm

1. Add an entry to `arms.json`: `"name": {"command": "...", "note": "..."}`. The command is a shell template with
   `{input}` (a copy of the board, project files beside it), `{output}`, `{seed}`, `{time}` (default 120 s),
   `{workdir}` (the run folder), `{py}` (the haslam venv Python) and `{repo}`. Write `{workdir}/report.json` to get
   `start_necked`. `"classes": "min"` routes a copy whose power classes are at the board minimum; scoring always uses
   the board's own classes.
2. Bridge options go in as `--set KEY=VALUE` on `haslam.route.cli route` (bridge.DEFAULT_OPTS keys); fork settings
   the bridge does not expose need a bridge change (`bridge.router_settings`).
3. `run_arm.py --all --arms name -j 2`, then `report.py`: the second table pairs every arm with `baseline` by board
   and seed. With 3 seeds per board, read a difference as real only when it is consistent across seeds (better/worse
   column) and larger than the seed spread of `baseline`.

## Baseline (seeds 1-3, `--time 120`)

All three arms (`python3 report.py --markdown`):

| arm | board | seeds | unrouted | DRC errors | too narrow mm per power net (mean) | neck mm | share_neck | deficit | wc fails | wall s |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 6.6, VIN 2.3, VOUT 21.1 | 30.1 | 0.64 | 0.38 | 3 | 25 |
| baseline | dense_cross | 3 | 0 | 0 | GND 47.9, SW 8.6, VIN 0.5, VOUT 34.2 | 91.2 | 0.60 | 0.50 | 4 | 34 |
| baseline | ldo_sot23 | 3 | 0 | 0 | GND 7.6, VIN 5.9, VOUT 3.8 | 17.2 | 0.68 | 0.62 | 2.7 | 10 |
| baseline | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 26.0, GND 0.9, VBAT 19.8, VBUS 11.9 | 58.8 | 0.80 | 0.64 | 4.3 | 35 |
| classmin | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 8.6, VIN 6.2, VOUT 20.7 | 35.6 | 0.78 | 0.57 | 3 | 21 |
| classmin | dense_cross | 3 | 0 | 0 | GND 49.7, SW 9.5, VIN 10.2, VOUT 38.8 | 108.2 | 0.78 | 0.61 | 4 | 31 |
| classmin | ldo_sot23 | 3 | 0 | 0 | GND 7.4, VIN 8.8, VOUT 3.8 | 20.0 | 1.00 | 0.76 | 3 | 10 |
| classmin | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 1.1, /USB/BB_SW2 30.1, GND 0.6, VBAT 19.8, VBUS 18.7 | 70.3 | 0.89 | 0.79 | 5 | 28 |
| neckdown | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 0.5, VIN 0.6, VOUT 12.5 | 13.6 | 0.26 | 0.18 | 2 | 22 |
| neckdown | dense_cross | 3 | 0 | 0 | GND 24.5, SW 0.7, VIN 0.4, VOUT 31.2 | 56.8 | 0.38 | 0.36 | 3 | 34 |
| neckdown | ldo_sot23 | 3 | 0 | 0 | GND 7.8, VIN 0.0, VOUT 0.0 | 7.8 | 0.18 | 0.14 | 0.7 | 11 |
| neckdown | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 32.1, GND 1.0, VBAT 18.4, VBUS 11.0 | 62.6 | 0.81 | 0.63 | 4.3 | 40 |

| arm vs baseline | board | pairs | d neck mm | d share_neck | d unrouted | d DRC errors | neck better/worse |
|---|---|---|---|---|---|---|---|
| classmin | buck_tssop | 3 | +5.5 | +0.137 | +0.00 | +0.00 | 0/2 |
| classmin | dense_cross | 3 | +17.0 | +0.190 | +0.00 | +0.00 | 0/3 |
| classmin | ldo_sot23 | 3 | +2.8 | +0.319 | +0.00 | +0.00 | 1/1 |
| classmin | obd_u301 | 3 | +11.5 | +0.085 | +0.00 | +0.00 | 0/3 |
| classmin | (all) | 12 | +9.2 | +0.183 | +0.00 | +0.00 | 1/9 |
| neckdown | buck_tssop | 3 | -16.4 | -0.376 | +0.00 | +0.00 | 3/0 |
| neckdown | dense_cross | 3 | -34.4 | -0.212 | +0.00 | +0.00 | 3/0 |
| neckdown | ldo_sot23 | 3 | -9.4 | -0.502 | +0.00 | +0.00 | 2/1 |
| neckdown | obd_u301 | 3 | +3.8 | +0.007 | +0.00 | +0.00 | 1/2 |
| neckdown | (all) | 12 | -14.1 | -0.271 | +0.00 | +0.00 | 9/3 |

Columns: unrouted and DRC errors summed over the seeds; per-net too-narrow mm (`neck_mm`), `neck mm` (board total),
share_neck, deficit, width_check failing nets (`wc fails`) and wall seconds are means over the seeds. `d` = arm minus
baseline, same board and seed; better/worse counts pairs beyond a 0.5 mm dead band.

1. Every run of every arm completes (0 unrouted, 0 DRC errors; warnings only: silkscreen, one `copper_sliver` on
   some dense_cross runs, dangling track/via on one obd_u301 baseline run). Width is the only thing that moves.
2. baseline draws every power net down to the board minimum 0.127 mm (each run's minimum width on every power net)
   and 0.60-0.80 of the length beyond 1 mm of the pads below class (`share_neck`): the W2 mechanism on boards with
   room. The fork's `start_necked` telemetry: 10-12 (buck_tssop), 23-26 (ldo_sot23), 50-64 (dense_cross), 44-78
   (obd_u301) connections routed at the neck from the start.
3. classmin (power classes at 0.127 mm) is the floor: share_neck 0.78-1.00 (below 1 where the finish stage's power
   copper widens). baseline's share_neck is only 0.09-0.32 below that floor.
4. neckdown (`--neckdown`: Freerouting's automatic neck-down at pins) more than halves the too-narrow length on the
   three generated boards (share_neck 0.64 -> 0.26, 0.68 -> 0.18, 0.60 -> 0.38; 8 of 9 pairs better), at no
   completion or DRC cost; SW and VIN then neck only to 0.39-0.40 mm (the TSSOP pin) and only at the pins. VOUT
   (2.0 mm into 0603 FB-divider and 0402 MCU pads) and GND on dense_cross stay mostly necked.
5. On obd_u301 neckdown changes nothing (share_neck 0.80 -> 0.81; 1 of 3 pairs better): the fork still starts 51-79
   connections necked and every power net still reaches 0.127 mm. The generated boards do not reproduce what holds
   the real board at the minimum; obd_u301 is the board to test a neck fix on.
6. Seed spread of baseline (neck mm): buck_tssop 22.6-34.9, ldo_sot23 8.3-23.5, dense_cross 82.7-102.3, obd_u301
   54.5-61.8. Run time: each route 10-43 s at --time 120 (the bridge stops early: COMPLETED); the 36 runs took
   8.7 min wall at -j 2 on 4 cores.

## Arms built from haslam's own routers (`haslam_arms.py`, branch `width/router-arms-haslam`)

Seeds 1-3, `--time 120`, one route at a time. Every arm runs the baseline's bridge (`haslam.route.cli route`); the
class-width copper comes from the critical grid router (`critical_grid.GridRouter` through `critical_modules.route_hop`
in a `critical.Session` with no modules: rule-D pad entries, necked only in the final piece into a land the width cannot
enter, `pad_entry.neck_width`).

| arm | what it does |
|---|---|
| `rails_first` | per power net without a zone of its own (widest class first): Prim tree from the largest pad, each pad joined to the copper laid so far at the class width (`route_hop` boxes_in on: no other pin walled in); locked; then the bridge. Bridge leaves opens: once more with the pre-routes unlocked, then the plain bridge, the board with fewer opens kept (1 of 12 runs, obd_u301 s3: plain kept) |
| `rails_first+nd` | rails_first, bridge `--neckdown` |
| `rewiden` | bridge, then up to 3 rounds: every neck run (narrow tracks between pads, junctions or wide copper, >= 0.5 mm beyond 1 mm of pads) ripped and its net's islands re-joined at the class width (boxes_in off: every pin is routed), put back when no route; a round kept when KiCad DRC is no worse |
| `rewiden_rip` | rewiden; a run with no route may rip unlocked signal tracks/vias within 1.5 mm (those the new copper does not hit come back), ripped nets re-joined by `cli lastmile`; a worse rip-up round falls back to the round without |
| `corridor_z` | rails_first's trees, less necks and 0.5 mm round lands narrower than the class, as `haslam-crit:` zones (priority 50) + locked vias; the bridge routes all and joins them; kept as zones `power-corridor:` |
| `corridor` | as corridor_z, then the zones dropped and the tree's centreline drawn at class width (joins ending inside carried to it; pieces a DRC error names dropped) |
| `zones_neck` | bridge + `power_copper --mode vector --vector-out zones` (W10), kept when DRC is no worse: the reference post-pass |
| `rails_first+rw`, `+z`, `+rw+z` | rails_first, then rewiden and/or zones_neck |
| `rails_whole+rwr(+z)` | rails_first `--whole` (a net's pre-route kept only when its whole tree routes), then rewiden `--rip` (then zones_neck) |

Per arm and board (`python3 report.py --markdown`; classmin as above):

| arm | board | seeds | unrouted | DRC errors | too narrow mm per power net (mean) | neck mm | share_neck | deficit | wc fails | wall s |
|---|---|---|---|---|---|---|---|---|---|---|
| baseline | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 6.6, VIN 2.3, VOUT 21.1 | 30.1 | 0.64 | 0.38 | 3 | 25 |
| baseline | dense_cross | 3 | 0 | 0 | GND 47.9, SW 8.6, VIN 0.5, VOUT 34.2 | 91.2 | 0.60 | 0.50 | 4 | 34 |
| baseline | ldo_sot23 | 3 | 0 | 0 | GND 7.6, VIN 5.9, VOUT 3.8 | 17.2 | 0.68 | 0.62 | 2.7 | 10 |
| baseline | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 26.0, GND 0.9, VBAT 19.8, VBUS 11.9 | 58.8 | 0.80 | 0.64 | 4.3 | 35 |
| corridor | buck_tssop | 3 | 1 | 0 | GND 0.0, SW 3.9, VIN 2.3, VOUT 6.0 | 12.3 | 0.18 | 0.24 | 2.7 | 32 |
| corridor | dense_cross | 3 | 5 | 0 | GND 10.8, SW 3.7, VIN 1.5, VOUT 1.8 | 17.9 | 0.11 | 0.25 | 3.3 | 66 |
| corridor | ldo_sot23 | 3 | 6 | 0 | GND 0.0, VIN 0.6, VOUT 0.0 | 0.6 | 0.02 | 0.20 | 0 | 19 |
| corridor | obd_u301 | 3 | 3 | 0 | /USB/BB_SW1 0.1, /USB/BB_SW2 4.3, GND 2.2, VBAT 28.8, VBUS 2.8 | 38.2 | 0.55 | 0.47 | 4 | 59 |
| corridor_z | buck_tssop | 3 | 6 | 0 | GND 0.0, SW 0.0, VIN 0.2, VOUT 2.4 | 2.7 | 0.13 | 0.35 | 0 | 32 |
| corridor_z | dense_cross | 3 | 2 | 0 | GND 12.2, SW 0.0, VIN 0.2, VOUT 0.3 | 12.8 | 0.38 | 0.63 | 0.7 | 69 |
| corridor_z | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.42 | 0 | 20 |
| corridor_z | obd_u301 | 3 | 2 | 0 | /USB/BB_SW1 0.1, /USB/BB_SW2 4.3, GND 2.2, VBAT 28.8, VBUS 2.5 | 38.0 | 0.81 | 0.63 | 4 | 70 |
| neckdown | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 0.5, VIN 0.6, VOUT 12.5 | 13.6 | 0.26 | 0.18 | 2 | 22 |
| neckdown | dense_cross | 3 | 0 | 0 | GND 24.5, SW 0.7, VIN 0.4, VOUT 31.2 | 56.8 | 0.38 | 0.36 | 3 | 34 |
| neckdown | ldo_sot23 | 3 | 0 | 0 | GND 7.8, VIN 0.0, VOUT 0.0 | 7.8 | 0.18 | 0.14 | 0.7 | 11 |
| neckdown | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 32.1, GND 1.0, VBAT 18.4, VBUS 11.0 | 62.6 | 0.81 | 0.63 | 4.3 | 40 |
| rails_first | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 1.0, VIN 0.8, VOUT 1.0 | 2.8 | 0.05 | 0.08 | 2 | 34 |
| rails_first | dense_cross | 3 | 0 | 0 | GND 20.3, SW 1.0, VIN 2.0, VOUT 3.6 | 26.9 | 0.17 | 0.24 | 2 | 60 |
| rails_first | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.9 | 0.9 | 0.04 | 0.13 | 0 | 18 |
| rails_first | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 8.6, /USB/BB_SW2 23.7, GND 2.7, VBAT 17.3, VBUS 6.3 | 58.5 | 0.68 | 0.56 | 4.3 | 86 |
| rails_first+nd | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 1.0, VIN 0.8, VOUT 1.0 | 2.8 | 0.05 | 0.08 | 2 | 35 |
| rails_first+nd | dense_cross | 3 | 0 | 0 | GND 17.0, SW 1.2, VIN 2.0, VOUT 3.9 | 24.0 | 0.16 | 0.21 | 2.3 | 77 |
| rails_first+nd | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.9 | 0.9 | 0.04 | 0.13 | 0 | 17 |
| rails_first+nd | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 10.6, /USB/BB_SW2 21.7, GND 1.0, VBAT 25.3, VBUS 8.1 | 66.7 | 0.71 | 0.57 | 4 | 61 |
| rails_first+rw | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 1.0, VIN 0.2, VOUT 0.0 | 1.2 | 0.02 | 0.07 | 1 | 37 |
| rails_first+rw | dense_cross | 3 | 0 | 0 | GND 0.6, SW 1.0, VIN 0.2, VOUT 0.4 | 2.1 | 0.01 | 0.12 | 1 | 76 |
| rails_first+rw | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.11 | 0 | 17 |
| rails_first+rw | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 8.6, /USB/BB_SW2 20.9, GND 2.7, VBAT 14.0, VBUS 2.3 | 48.5 | 0.58 | 0.48 | 4 | 115 |
| rails_first+rw+z | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.07 | 0 | 49 |
| rails_first+rw+z | dense_cross | 3 | 0 | 0 | GND 0.0, SW 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.11 | 0 | 81 |
| rails_first+rw+z | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.11 | 0 | 24 |
| rails_first+rw+z | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 8.6, /USB/BB_SW2 20.9, GND 1.4, VBAT 10.0, VBUS 2.3 | 43.2 | 0.52 | 0.48 | 4 | 106 |
| rails_first+z | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.08 | 0 | 41 |
| rails_first+z | dense_cross | 3 | 0 | 0 | GND 7.4, SW 0.0, VIN 0.0, VOUT 0.0 | 7.4 | 0.05 | 0.22 | 0 | 66 |
| rails_first+z | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.13 | 0 | 18 |
| rails_first+z | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 8.6, /USB/BB_SW2 23.7, GND 1.4, VBAT 10.3, VBUS 4.7 | 48.7 | 0.57 | 0.57 | 4 | 90 |
| rails_whole+rwr | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 1.0, VIN 0.2, VOUT 0.0 | 1.2 | 0.02 | 0.07 | 1 | 34 |
| rails_whole+rwr | dense_cross | 3 | 0 | 0 | GND 2.9, SW 1.0, VIN 0.2, VOUT 3.2 | 7.3 | 0.06 | 0.17 | 2.7 | 74 |
| rails_whole+rwr | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.11 | 0 | 16 |
| rails_whole+rwr | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 17.7, GND 0.9, VBAT 16.8, VBUS 0.2 | 35.8 | 0.52 | 0.47 | 4 | 61 |
| rails_whole+rwr+z | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.07 | 0 | 43 |
| rails_whole+rwr+z | dense_cross | 3 | 0 | 0 | GND 0.3, SW 0.0, VIN 0.0, VOUT 1.6 | 1.8 | 0.02 | 0.17 | 0 | 88 |
| rails_whole+rwr+z | ldo_sot23 | 3 | 0 | 0 | GND 0.0, VIN 0.0, VOUT 0.0 | 0.0 | 0.00 | 0.11 | 0 | 20 |
| rails_whole+rwr+z | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 17.7, GND 0.8, VBAT 12.4, VBUS 0.1 | 31.2 | 0.45 | 0.47 | 4 | 72 |
| rewiden | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 1.1, VIN 0.5, VOUT 12.9 | 14.4 | 0.28 | 0.20 | 0.3 | 30 |
| rewiden | dense_cross | 3 | 0 | 0 | GND 10.7, SW 7.2, VIN 0.5, VOUT 13.3 | 31.8 | 0.22 | 0.25 | 3.3 | 54 |
| rewiden | ldo_sot23 | 3 | 0 | 0 | GND 0.2, VIN 0.3, VOUT 0.0 | 0.5 | 0.03 | 0.35 | 1 | 28 |
| rewiden | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 17.7, GND 0.9, VBAT 16.8, VBUS 0.2 | 35.8 | 0.52 | 0.47 | 4 | 57 |
| rewiden_rip | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 1.1, VIN 0.5, VOUT 2.4 | 4.0 | 0.08 | 0.10 | 0 | 38 |
| rewiden_rip | dense_cross | 3 | 0 | 0 | GND 6.2, SW 1.2, VIN 0.5, VOUT 1.3 | 9.2 | 0.07 | 0.16 | 2.7 | 63 |
| rewiden_rip | ldo_sot23 | 3 | 0 | 0 | GND 0.2, VIN 0.3, VOUT 0.0 | 0.5 | 0.03 | 0.35 | 1 | 16 |
| rewiden_rip | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 17.7, GND 0.9, VBAT 16.8, VBUS 0.2 | 35.8 | 0.52 | 0.47 | 4 | 71 |
| zones_neck | buck_tssop | 3 | 0 | 0 | GND 0.0, SW 0.6, VIN 0.0, VOUT 3.5 | 4.0 | 0.09 | 0.38 | 0.3 | 31 |
| zones_neck | dense_cross | 3 | 0 | 0 | GND 10.3, SW 0.2, VIN 0.0, VOUT 4.6 | 15.1 | 0.10 | 0.50 | 0.3 | 43 |
| zones_neck | ldo_sot23 | 3 | 0 | 0 | GND 0.1, VIN 1.2, VOUT 2.0 | 3.3 | 0.13 | 0.62 | 0 | 19 |
| zones_neck | obd_u301 | 3 | 0 | 0 | /USB/BB_SW1 0.2, /USB/BB_SW2 26.0, GND 0.8, VBAT 12.9, VBUS 5.1 | 44.9 | 0.61 | 0.64 | 4 | 46 |

Paired with baseline (same board and seed):

| arm vs baseline | board | pairs | d neck mm | d share_neck | d unrouted | d DRC errors | neck better/worse |
|---|---|---|---|---|---|---|---|
| corridor | buck_tssop | 3 | -17.8 | -0.463 | +0.33 | +0.00 | 3/0 |
| corridor | dense_cross | 3 | -73.4 | -0.486 | +1.67 | +0.00 | 3/0 |
| corridor | ldo_sot23 | 3 | -16.7 | -0.660 | +2.00 | +0.00 | 3/0 |
| corridor | obd_u301 | 3 | -20.6 | -0.252 | +1.00 | +0.00 | 3/0 |
| corridor | (all) | 12 | -32.1 | -0.465 | +1.25 | +0.00 | 12/0 |
| corridor_z | buck_tssop | 3 | -27.4 | -0.508 | +2.00 | +0.00 | 3/0 |
| corridor_z | dense_cross | 3 | -78.5 | -0.214 | +0.67 | +0.00 | 3/0 |
| corridor_z | ldo_sot23 | 3 | -17.2 | -0.681 | +0.00 | +0.00 | 3/0 |
| corridor_z | obd_u301 | 3 | -20.9 | +0.012 | +0.67 | +0.00 | 3/0 |
| corridor_z | (all) | 12 | -36.0 | -0.348 | +0.83 | +0.00 | 12/0 |
| neckdown | buck_tssop | 3 | -16.4 | -0.376 | +0.00 | +0.00 | 3/0 |
| neckdown | dense_cross | 3 | -34.4 | -0.212 | +0.00 | +0.00 | 3/0 |
| neckdown | ldo_sot23 | 3 | -9.4 | -0.502 | +0.00 | +0.00 | 2/1 |
| neckdown | obd_u301 | 3 | +3.8 | +0.007 | +0.00 | +0.00 | 1/2 |
| neckdown | (all) | 12 | -14.1 | -0.271 | +0.00 | +0.00 | 9/3 |
| rails_first | buck_tssop | 3 | -27.3 | -0.588 | +0.00 | +0.00 | 3/0 |
| rails_first | dense_cross | 3 | -64.3 | -0.425 | +0.00 | +0.00 | 3/0 |
| rails_first | ldo_sot23 | 3 | -16.3 | -0.643 | +0.00 | +0.00 | 3/0 |
| rails_first | obd_u301 | 3 | -0.3 | -0.116 | +0.00 | +0.00 | 1/1 |
| rails_first | (all) | 12 | -27.1 | -0.443 | +0.00 | +0.00 | 10/1 |
| rails_first+nd | buck_tssop | 3 | -27.3 | -0.588 | +0.00 | +0.00 | 3/0 |
| rails_first+nd | dense_cross | 3 | -67.2 | -0.440 | +0.00 | +0.00 | 3/0 |
| rails_first+nd | ldo_sot23 | 3 | -16.3 | -0.643 | +0.00 | +0.00 | 3/0 |
| rails_first+nd | obd_u301 | 3 | +7.9 | -0.089 | +0.00 | +0.00 | 0/3 |
| rails_first+nd | (all) | 12 | -25.7 | -0.440 | +0.00 | +0.00 | 9/3 |
| rails_first+rw | buck_tssop | 3 | -28.9 | -0.619 | +0.00 | +0.00 | 3/0 |
| rails_first+rw | dense_cross | 3 | -89.1 | -0.582 | +0.00 | +0.00 | 3/0 |
| rails_first+rw | ldo_sot23 | 3 | -17.2 | -0.681 | +0.00 | +0.00 | 3/0 |
| rails_first+rw | obd_u301 | 3 | -10.3 | -0.218 | +0.00 | +0.00 | 3/0 |
| rails_first+rw | (all) | 12 | -36.4 | -0.525 | +0.00 | +0.00 | 12/0 |
| rails_first+rw+z | buck_tssop | 3 | -30.1 | -0.641 | +0.00 | +0.00 | 3/0 |
| rails_first+rw+z | dense_cross | 3 | -91.2 | -0.595 | +0.00 | +0.00 | 3/0 |
| rails_first+rw+z | ldo_sot23 | 3 | -17.2 | -0.681 | +0.00 | +0.00 | 3/0 |
| rails_first+rw+z | obd_u301 | 3 | -15.6 | -0.284 | +0.00 | +0.00 | 3/0 |
| rails_first+rw+z | (all) | 12 | -38.5 | -0.550 | +0.00 | +0.00 | 12/0 |
| rails_first+z | buck_tssop | 3 | -30.1 | -0.641 | +0.00 | +0.00 | 3/0 |
| rails_first+z | dense_cross | 3 | -83.9 | -0.549 | +0.00 | +0.00 | 3/0 |
| rails_first+z | ldo_sot23 | 3 | -17.2 | -0.681 | +0.00 | +0.00 | 3/0 |
| rails_first+z | obd_u301 | 3 | -10.1 | -0.231 | +0.00 | +0.00 | 3/0 |
| rails_first+z | (all) | 12 | -35.3 | -0.525 | +0.00 | +0.00 | 12/0 |
| rails_whole+rwr | buck_tssop | 3 | -28.9 | -0.619 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr | dense_cross | 3 | -83.9 | -0.534 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr | ldo_sot23 | 3 | -17.2 | -0.681 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr | obd_u301 | 3 | -23.0 | -0.282 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr | (all) | 12 | -38.3 | -0.529 | +0.00 | +0.00 | 12/0 |
| rails_whole+rwr+z | buck_tssop | 3 | -30.1 | -0.641 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr+z | dense_cross | 3 | -89.4 | -0.580 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr+z | ldo_sot23 | 3 | -17.2 | -0.681 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr+z | obd_u301 | 3 | -27.6 | -0.351 | +0.00 | +0.00 | 3/0 |
| rails_whole+rwr+z | (all) | 12 | -41.1 | -0.563 | +0.00 | +0.00 | 12/0 |
| rewiden | buck_tssop | 3 | -15.7 | -0.363 | +0.00 | +0.00 | 3/0 |
| rewiden | dense_cross | 3 | -59.4 | -0.379 | +0.00 | +0.00 | 3/0 |
| rewiden | ldo_sot23 | 3 | -16.7 | -0.649 | +0.00 | +0.00 | 3/0 |
| rewiden | obd_u301 | 3 | -23.0 | -0.282 | +0.00 | +0.00 | 3/0 |
| rewiden | (all) | 12 | -28.7 | -0.418 | +0.00 | +0.00 | 12/0 |
| rewiden_rip | buck_tssop | 3 | -26.1 | -0.563 | +0.00 | +0.00 | 3/0 |
| rewiden_rip | dense_cross | 3 | -82.1 | -0.529 | +0.00 | +0.00 | 3/0 |
| rewiden_rip | ldo_sot23 | 3 | -16.7 | -0.649 | +0.00 | +0.00 | 3/0 |
| rewiden_rip | obd_u301 | 3 | -23.0 | -0.282 | +0.00 | +0.00 | 3/0 |
| rewiden_rip | (all) | 12 | -37.0 | -0.506 | +0.00 | +0.00 | 12/0 |
| zones_neck | buck_tssop | 3 | -26.1 | -0.555 | +0.00 | +0.00 | 3/0 |
| zones_neck | dense_cross | 3 | -76.1 | -0.497 | +0.00 | +0.00 | 3/0 |
| zones_neck | ldo_sot23 | 3 | -13.9 | -0.550 | +0.00 | +0.00 | 3/0 |
| zones_neck | obd_u301 | 3 | -13.9 | -0.192 | +0.00 | +0.00 | 3/0 |
| zones_neck | (all) | 12 | -32.5 | -0.449 | +0.00 | +0.00 | 12/0 |

Paired with neckdown, all boards (`--base neckdown`):

| arm vs neckdown | board | pairs | d neck mm | d share_neck | d unrouted | d DRC errors | neck better/worse |
| corridor | (all) | 12 | -18.0 | -0.195 | +1.25 | +0.00 | 8/4 |
| corridor_z | (all) | 12 | -21.9 | -0.077 | +0.83 | +0.00 | 10/1 |
| rails_first | (all) | 12 | -13.0 | -0.172 | +0.00 | +0.00 | 10/2 |
| rails_first+nd | (all) | 12 | -11.6 | -0.169 | +0.00 | +0.00 | 9/3 |
| rails_first+rw | (all) | 12 | -22.3 | -0.254 | +0.00 | +0.00 | 11/0 |
| rails_first+rw+z | (all) | 12 | -24.4 | -0.279 | +0.00 | +0.00 | 11/0 |
| rails_first+z | (all) | 12 | -21.2 | -0.255 | +0.00 | +0.00 | 11/0 |
| rails_whole+rwr | (all) | 12 | -24.2 | -0.258 | +0.00 | +0.00 | 11/0 |
| rails_whole+rwr+z | (all) | 12 | -27.0 | -0.292 | +0.00 | +0.00 | 11/0 |
| rewiden | (all) | 12 | -14.6 | -0.147 | +0.00 | +0.00 | 10/1 |
| rewiden_rip | (all) | 12 | -22.9 | -0.235 | +0.00 | +0.00 | 11/0 |
| zones_neck | (all) | 12 | -18.4 | -0.178 | +0.00 | +0.00 | 10/2 |

The `+z` arms paired with zones_neck, all boards (`--base zones_neck`):

| arm vs zones_neck | board | pairs | d neck mm | d share_neck | d unrouted | d DRC errors | neck better/worse |
|---|---|---|---|---|---|---|---|
| rails_first+rw+z | (all) | 12 | -6.0 | -0.102 | +0.00 | +0.00 | 10/2 |
| rails_first+z | (all) | 12 | -2.8 | -0.077 | +0.00 | +0.00 | 9/2 |
| rails_whole+rwr+z | (all) | 12 | -8.6 | -0.115 | +0.00 | +0.00 | 12/0 |

1. Completion and DRC: every run of rails_first(+nd), rewiden(_rip), zones_neck and the combinations has 0 unrouted and
   0 DRC errors. corridor_z (10 opens in 12 runs) and corridor (15 opens) lose completion: worse whatever their width.
   Warnings rise: `track_dangling` 2 (baseline, 12 runs) -> 9-30 (short grid-router pieces at pad ends, rewiden
   leftovers); `via_dangling` 2 -> up to 5. No new warning type.
2. `rails_first` removes most of the neck on the generated boards (neck mm 30.1 -> 2.8, 91.2 -> 26.9, 17.2 -> 0.9;
   share_neck 0.05-0.17), twice neckdown's gain, and leaves obd_u301 as it is (58.5): there VBAT's 2.05 mm tree
   joins none of its pads and BB_SW1/2 and VBUS only some, and the partial locked trees wall in U301's VBAT pins
   (s3: 2 opens, rescued by the plain bridge). neckdown adds nothing on top (rails_first+nd = rails_first, obd worse).
3. `rewiden` is the first arm that moves obd_u301 (58.8 -> 35.8, 3/3 seeds; VBUS 11.9 -> 0.2, BB_SW2 26.0 -> 17.7):
   with the copper of the finished board as the obstacle set, single connections find class-width paths a whole tree
   does not. Its rip-up variant adds nothing on obd_u301 (what blocks VBAT and BB_SW2 there is pads, not signal
   copper: a test that removed every unlocked foreign track and via within 4 mm still found no route) and gains on
   dense_cross (31.8 -> 9.2) and buck_tssop (14.4 -> 4.0).
4. Best track-only arms: `rails_first+rw` (generated boards 1.2 / 2.1 / 0.0 mm, obd_u301 48.5) and `rails_whole+rwr`
   (1.2 / 7.3 / 0.0, obd_u301 35.8): -36.4 and -38.3 mm vs baseline, 12/0 pairs better/worse, deficit 0.07-0.17
   on the generated boards (baseline 0.38-0.62).
5. zones_neck on top: `rails_whole+rwr+z` is the best arm (-41.1 mm vs baseline, -27.0 vs neckdown, -8.6 vs
   zones_neck alone, 12/12 pairs better than zones_neck; width_check fails 0 on the generated boards). neck_mm leaves
   out track inside a same-net zone outline, so a pour counts as width: compare the `+z` arms with zones_neck, the rest
   with each other.
6. Cost: wall 1.5-3x baseline (rails_first's grid trees 6-35 s, rewiden's DRC per round 2-5 s; obd_u301 rescue runs
   up to 194 s).

## Sources

- Mechanism and corpus numbers: [power-net-track-width W2, W9, W10](../../../../docs/research/routing/power-net-track-width.md).
- Measures: `haslam/src/haslam/route/width_human.py`, `tools/research/llm-design/synth/scripts/width_check.py`.
