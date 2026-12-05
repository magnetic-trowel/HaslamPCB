<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-width router harness (`power_width_bench`)

Scope: a small, fast A/B harness for power-net track width in haslam's router: four fixed-placement 2-layer boards
with current-sized net classes, a runner that routes one arm x board x seed and scores the re-opened board, a report,
and the baseline table. Not here: the mechanism and corpus results ->
[power-net-track-width](../../../../docs/research/routing/power-net-track-width.md) (W2 router, W9 metric, W10
post-passes); the bridge -> `haslam/src/haslam/route/bridge.py`.
Keys: power_width_bench, power width harness, track width A/B, share_neck, neck_mm, classmin, neckdown arm, start_necked,
nd_nostart, pad_stubs, breakout stubs, fat_pins, fatpads, neck_rewiden, nd_rewiden3, neck_corridor_um, nd_corridor_end,
nd_rwend, BB_SW2 blockers, rails_first, rewiden, corridor, haslam_arms, rails_whole, zones_neck, placement arms,
power_room, escape_room, face_partner, channel_reserve, push_blockers, selective neck, neck selective, rwrz+neck_selective,
tombstone_check, land_entry, balance, pad_balance, balance_replay, tombstone_physics, rwrz+neck_selective+balance,
place_arm, haslam-placed arms, hp+rwrz, hp+ndce, hpa+rwrz, power_approach, ApproachTerm, WithApproach, power_repair,
move-and-repair, +rep, width_sweep, WidthSweep, cor+ws2+steps, HASLAM_FR_EXTRA, fr_extra,
HASLAM_LM_WIDTH_STEPS, Freerouting slot, solar_ups, buck_tssop, ldo_sot23, dense_cross, obd_u301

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

## Router-input arms (branch `width/router-arms-dsn`, seeds 1-3, `--time 120`)

Arms (`arms.json`): `nd_nostart` = neckdown + `--set start_necked=false` (bridge option from `5895488`; the bridge
default stays the fork's true); `nd_nostart_floor` + `neck_floor=class` (neck 0.20 / 0.25 mm, not 0.127); `stubs` =
nd_nostart on a copy with locked breakout stubs (`haslam.route.pad_stubs`); `stubs_sn` the same with start_necked on;
`stubs_neck` = stubs + a locked neck run (any legal width, <= 4 mm) where no breakout fits; `fatpads` = neckdown +
bridge `fat_pins` (DSN-only landing polygon: convex hull of pad + stub corridor); `fatpads_nostart` + start_necked off.

| arm | buck_tssop | dense_cross | ldo_sot23 | obd_u301 | unrouted | DRC errors | d neck vs baseline / neckdown (all 12) |
|---|---|---|---|---|---|---|---|
| baseline | 30.1 | 91.2 | 17.2 | 58.8 | 0 | 0 | - |
| neckdown | 13.6 | 56.8 | 7.8 | 62.6 | 0 | 0 | -14.1 (9/3) / - |
| nd_nostart | 9.1 | 30.4 | 0.6 | 42.3 | 1 (obd s2, BB_BOOT1) | 0 | -28.7 (12/0) / -14.6 (10/0) |
| nd_nostart_floor | 14.5 | 26.4 | 0.6 | 41.0 | 1 (obd s2, VBAT) | 0 | -28.7 (12/0) / -14.6 (9/1) |
| stubs | 14.3 | 18.9 | 1.8 | 42.0 | 0 | 0 | -30.1 (12/0) / -16.0 (10/2) |
| stubs_neck | 14.2 | 27.3 | 1.8 | 48.5 | 0 | 0 | -26.4 (12/0) / -12.3 (10/2) |
| stubs_sn | 27.0 | 98.5 | 17.3 | 72.3 | 0 | 0 | +4.5 (5/7) / +18.6 (2/10) |
| fatpads | 17.0 | 44.7 | 13.3 | 54.9 | 0 | 0 | -16.9 (9/3) / -2.7 (5/7) |
| fatpads_nostart | 9.1 | 25.9 | 2.1 | 51.0 | 0 | 4 (buck s3: short SW-BOOT at C5) | -27.3 (11/1) / -13.2 (8/3) |

Cells: neck mm, mean of 3 seeds; better/worse pairs in brackets (0.5 mm band). Per-seed rows: `report.py`.

1. obd_u301 diagnosis. The fork necks every power net there at its **first** connection (fork log: "Necked retry routed
   net" for BB_SW1, VBAT, BB_VCC, VBUS, BB_SW2 in pass 1, with and without neckdown, with and without plane escapes);
   start_necked then carries the neck to the rest of the net (51-79 "start necked" connections: a count over the
   21-39 rip-up passes this board takes for its one hard BB_RT connection, against 3 on buck_tssop). The cause is the
   FE20 pin-out and the placement, not the bridge: VBAT (13, 17), SW1 (18), SW2 (3) and VBUS (4) are single 0.40 mm
   pins between other nets' pins 0.25 mm away, and C303-C305 sit 1-2 mm beyond the pin ends. A 2.05 mm track must
   stay narrow ~1.1 mm past the pin tips (sqrt((1.025 + 0.15)^2 - 0.45^2)), beyond the one expansion room the fork's
   pin neck-down narrows. Evidence: DSN surgery on the routed input (fork alone, neckdown): dropping U301's signal pins
   alone leaves VBAT, SW1, SW2, VBUS necked; dropping its GND pins too removes VBAT's neck retries; `pad_stubs.plan` finds no straight breakout >= 0.36 mm wide within
   2.5 mm for U301.13/17/18/3 (VBUS.4: 1.0 mm). buck_tssop's power pins are same-net corner groups (VIN 1-3, SW
   18-20), so its pin neck-down suffices. Ruled out: tie_pins (8 ties, all GND plane-escape stubs), the .kicad_dru
   (only absent-net functional spacing), class grouping (classes as the board's), pad shapes (same polygon as
   buck's TSSOP). The 19 "pre-existing clearance violations" the fork reports are haslam's GND escape vias (1.94 mm
   class vias) and appear on buck_tssop too (21); KiCad's DRC is clean.
2. start_necked is the lever: off (nd_nostart) halves neckdown's neck mm on every board, obd_u301 included
   (62.6 -> 42.3). On obd_u301 BB_SW2 (26 mm) and VBAT (14 mm) stay necked in every arm: their whole connections are
   retried at the neck even from a stub end where the class width fits (stubs_neck: BB_SW2 100 % narrow), so
   their bottleneck is on the way around the package as well as at the pin; only a fork change (neck only near the
   pad) can reach it.
3. Stubs need start_necked off: with it on, the narrow locked stubs seed neckedRouteNets (stubs_sn, worse than
   baseline). With it off they add little to nd_nostart (paired -1.4 mm over 12, 3/6 better/worse; dense_cross
   -11.6, ldo_sot23 +1.2: a GND stub's constant 1.8 mm), but complete every run.
4. fatpads: a non-convex landing polygon is split by the fork into a core pin and auxiliary obstacles and other
   nets then cross the real pad (first run: EN over VIN's U1.3, 2 errors on every buck_tssop seed); convex hulls fix
   that. With start_necked on it does little (vs neckdown -2.7, 5/7); off, one buck_tssop seed shorts SW to C5's BOOT
   pad beside the fattened C5.2: worse than nd_nostart.
5. To take to the corpus: nd_nostart (bridge neckdown=True, start_necked=False) against control-w48, watching
   completion (1 open connection in 12 runs here); stubs as a second arm only if it holds completion there.

## Fork neck arms (branch `width/router-fork-neck`, seeds 1-3, `--time 120`)

All on the nd_nostart setting (neckdown, start_necked off) with a patched fork,
[`freerouting-patches/0001-neck-rewiden-corridor.patch`](../freerouting-patches/README.md) (06d2686 + three
`autorouter` settings, bridge opts of the same names). `nd_rewiden` / `nd_rewiden3`: after each necked connection,
re-widen every 0.1 mm piece of its neck trace that clears at class width (3: else at 2/3 or 1/3 of the way from neck to
class); `nd_corridor`: + the necked retry first searches a route with room for the class width beyond 2 mm of the pins;
`nd_rwend` / `nd_corridor_end`: re-widen (3 steps) once when Freerouting's routing ends, keeping the neck within 2 mm
of every open connection's airline. Report: `report.py --base nd_nostart --arms nd_nostart,nd_rewiden,...`.

| arm | board | unrouted | DRC errors | neck mm | share_neck | deficit | wc fails | wall s | d neck mm vs nd_nostart (better/worse) |
|---|---|---|---|---|---|---|---|---|---|
| nd_nostart | buck_tssop | 0 | 0 | 9.1 | 0.16 | 0.13 | 2.7 | 21 | - |
| nd_nostart | dense_cross | 0 | 0 | 30.4 | 0.20 | 0.21 | 3.7 | 33 | - |
| nd_nostart | ldo_sot23 | 0 | 0 | 0.6 | 0.01 | 0.05 | 0 | 12 | - |
| nd_nostart | obd_u301 | 1 | 0 | 42.3 | 0.51 | 0.45 | 4 | 45 | - |
| nd_rewiden | buck_tssop | 0 | 0 | 3.8 | 0.06 | 0.08 | 2.7 | 20 | -5.4 (1/0) |
| nd_rewiden | dense_cross | 0 | 0 | 17.7 | 0.11 | 0.14 | 3.3 | 36 | -12.7 (3/0) |
| nd_rewiden | ldo_sot23 | 0 | 0 | 0.0 | 0.00 | 0.04 | 0 | 12 | -0.6 (2/0) |
| nd_rewiden | obd_u301 | **2** | 0 | 29.7 | 0.31 | 0.31 | 4 | 60 | -12.6 (3/0) |
| nd_rewiden3 | buck_tssop | 0 | 0 | 3.9 | 0.06 | 0.08 | 2.7 | 31 | -5.2 (1/0) |
| nd_rewiden3 | dense_cross | 0 | 0 | 21.6 | 0.13 | 0.15 | 3 | 33 | -8.8 (3/0) |
| nd_rewiden3 | ldo_sot23 | 0 | 0 | 0.0 | 0.00 | 0.04 | 0 | 11 | -0.6 (2/0) |
| nd_rewiden3 | obd_u301 | 0 | 0 | 28.5 | 0.33 | 0.26 | 4 | 50 | -13.8 (3/0) |
| nd_corridor | buck_tssop | 0 | 0 | 3.6 | 0.05 | 0.08 | 2.3 | 20 | -5.5 (1/0) |
| nd_corridor | dense_cross | 0 | 0 | 11.2 | 0.07 | 0.13 | 3 | 43 | -19.2 (3/0) |
| nd_corridor | ldo_sot23 | 0 | 0 | 0.0 | 0.00 | 0.04 | 0 | 12 | -0.6 (2/0) |
| nd_corridor | obd_u301 | **4** | 0 | 25.1 | 0.29 | 0.29 | 4.3 | 68 | -17.2 (3/0) |
| nd_rwend | buck_tssop | 0 | 0 | 7.3 | 0.12 | 0.10 | 2.7 | 20 | -1.8 (1/0) |
| nd_rwend | dense_cross | 0 | 0 | 31.9 | 0.21 | 0.19 | 3.7 | 37 | +1.4 (1/2) |
| nd_rwend | ldo_sot23 | 0 | 0 | 0.3 | 0.01 | 0.04 | 0 | 15 | -0.3 (1/0) |
| nd_rwend | obd_u301 | 1 | 0 | 25.1 | 0.30 | 0.27 | 4 | 45 | -17.3 (3/0) |
| nd_corridor_end | buck_tssop | 0 | 0 | 3.5 | 0.05 | 0.07 | 2.3 | 19 | -5.6 (1/0) |
| nd_corridor_end | dense_cross | 0 | 0 | 13.2 | 0.08 | 0.11 | 3 | 39 | -17.2 (3/0) |
| nd_corridor_end | ldo_sot23 | 0 | 0 | 0.3 | 0.01 | 0.04 | 0 | 12 | -0.3 (1/0) |
| nd_corridor_end | obd_u301 | 1 | 0 | 32.7 | 0.37 | 0.32 | 4 | 56 | -9.6 (3/0) |

| arm, all 12 board-seeds | d neck mm vs nd_nostart | vs neckdown | vs baseline | d unrouted vs nd_nostart | better/worse vs nd_nostart |
|---|---|---|---|---|---|
| nd_rewiden | -7.8 | -22.4 | -36.5 | +1 | 9/0 |
| nd_rewiden3 | -7.1 | -21.7 | -35.8 | -1 | 9/0 |
| nd_corridor | -10.6 | -25.2 | -39.3 | +3 | 9/0 |
| nd_rwend | -4.5 | -19.1 | -33.2 | 0 | 6/2 |
| nd_corridor_end | -8.2 | -22.8 | -36.9 | 0 | 8/0 |

1. No arm adds a DRC error (0 on all 60 runs). Warnings besides silkscreen (same on every arm), over 12 runs:
   track_dangling nd_nostart 3, nd_rewiden 3, nd_rewiden3 0, nd_rwend 2, nd_corridor 7 (+1 via_dangling),
   nd_corridor_end 10 (+1 via_dangling).
2. Completion: the per-connection re-widen at class width only (nd_rewiden) leaves U301.12-U301.14 (BB_VCC, around
   VBAT's pin 13) open on obd_u301 s2 and s3: the widened VBAT takes the room the last mile needs. nd_corridor loses 1-2
   connections on every obd_u301 seed (s1: BB_BOOT2 and BB_VC). Both are worse than nd_nostart whatever their width. The end
   re-widen keeps nd_nostart's routing and its single open connection (s2 BB_BOOT1 in nd_rwend, as in nd_nostart;
   BB_BOOT2 in nd_corridor_end). obd_u301 seeds 4-6 (`--seeds 4,5,6`): unrouted nd_nostart 1 (s4), nd_rewiden3 1 (s4),
   nd_corridor_end 1 (s4); d neck mm vs nd_nostart -13.3 (nd_rewiden3) and -16.0 (nd_corridor_end), 3/0 each. Over 6
   obd_u301 seeds nd_rewiden3 has 1 open connection against nd_nostart's 2: no evidence it costs completion, but the
   same mechanism did in nd_rewiden.
3. Per-connection re-widening gains more than the end re-widen on the generated boards (dense_cross -8.8 vs +1.4): by the
   end other nets fill the space beside a necked trace. A corridor route leaves that space, so its end re-widen
   (nd_corridor_end) recovers most of it (-17.2) without nd_corridor's completion cost.
4. obd_u301 BB_SW2 (class 1.4 mm), still 13.5-16.7 mm below class (26.3 in nd_nostart). The re-widener's log (fork log,
   nd_rewiden s1, 24 re-widens of BB_SW2, 8.3 mm widened and 9.8 mm left per re-widen) names what keeps class width
   out beyond the U301.3 entry: the inductor's other pad L301.1 (BB_SW1) along the approach to L301.2, 2.9 mm per
   re-widen; VBAT's track in the same channel, 2.1 mm; BB_VCC's track and via, 1.1 mm; GND escape vias 0.6 mm;
   VBUS's track 0.6 mm; C305.1 (BB_BOOT2) 0.5 mm; BB_BOOT1's track 0.4 mm. So besides the FE20 pin, BB_SW2 is held
   narrow by L301's pad spacing at its destination and by VBAT/BB_VCC tracks routed earlier in the channel between
   U301 and L301 (the order the router takes the nets), not by any single obstacle. VBAT itself (2.05 mm) is kept
   narrow by L301.1 / L301.2 and BB_BOOT2's track for the same reason.
5. To take to the corpus: `nd_corridor_end` (bridge `neckdown=True, start_necked=False, neck_rewiden=3,
   neck_rewiden_end=True, neck_corridor_um=2000`, fork patch built as `-neck3`) as the arm with the largest gain at no
   completion or DRC cost here; `nd_rewiden3` (per connection, `neck_rewiden=3`) as the second arm, watched for
   completion. Not `nd_rewiden` or `nd_corridor` (completion). The fork patch must be merged into the fork (or the
   corpus host must build `-neck3`) first.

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

## Placement arms (branch `width/placement-room`, seeds 1-3, `--time 120`)

Each arm moves parts on the fixed bench placement, then routes with `nd_corridor_end` (`+ndce`) or
`rails_whole+rwr+z` (`+rwrz`); compare each with its own router (`+z` arms credit track under same-net zones). The
moves are a deterministic post-placement pass (`haslam.place.power_room`, CLI `python -m haslam.place.power_room
MODE in out`), not a placer run: haslam's placer re-places every part from a seed, so a placer run would not keep the
bench placement comparable. The placer has the P1 term too (setting `power_room` 1, below). Mover: smallest legal
step (0.1 mm spiral to 6 mm, own rotation first, a turn costs 1 mm), courtyards inside the outline and off every other
courtyard, pads >= copper-to-edge clearance, no reserved area of another net entered, no hot loop above 1.1 x its input
length; ICs (>= 3 pads on nets), connectors and locked parts are held.

| arm | what moves |
|---|---|
| `escape_room` (P1) | parts in a box w + 2c wide, 1.5 mm long, ahead of each small power pin (pad narrower than its class) of an IC; nets with a same-net zone skipped |
| `face_partner` (P2) | the largest-pad part on each small pin's net (inductor, bulk cap), turned and moved (<= 15 mm) so its pad on the net lies ahead of the pin and its other pads off the approach (segment length + 3 x its length inside other-net copper grown by w/2 + c or other courtyards); taken at >= 20 % and 1 mm lower cost; parts its courtyard lands on are pushed by the mover |
| `channel_reserve` (P4) | other-net pads in each power net's class-width spanning path (Prim over its parts, A* on a 0.2 mm grid: walls = held or same-net parts' other-net pads grown by w/2 + c, movable parts' pads 4 / cell), 2 rounds |
| `push_blockers` (P3) | `push_blockers.py`: route, name the other-net copper within w/2 + c of each too-narrow stretch, reserve the stretch's corridor, move every movable part with a pad in it, re-route; up to 4 routes, keeps the best (open, DRC errors, neck mm) |
| `all` | P2, then P1, then P4 |

Blockers come from the routed board (`push_blockers.py --blockers BOARD`), not from the fork's log: with
`neck_rewiden_end` the fork's end sweep logs no blockers, and the haslam-router arms have no log.

Neck mm (mean of seeds 1-3), paired d vs the same router on the bench placement (better/worse pairs, 0.5 mm band).
Every run completes, every run 0 DRC errors except `face_partner+rwrz` dense_cross s1 (1 clearance: a GND track
0.02 mm from R2's FB pad).

| arm | buck_tssop | dense_cross | ldo_sot23 | obd_u301 | open (12 runs) | displacement mm (obd / dense) | hot loop max ratio |
|---|---|---|---|---|---|---|---|
| nd_corridor_end | 3.5 | 13.2 | 0.3 | 32.7 | 1 | - | - |
| escape_room+ndce | = | = (no move) | 0.3 (+0.0) | 28.7 (-4.0, 2/1) | 0 | 2.4 / 0 | 1.077 |
| face_partner+ndce | 10.4 (+6.8, 0/2) | 23.5 (+10.3, 1/2) | 0.0 (-0.3) | 20.5 (-12.2, 3/0) | 0 | 37.9 / 20.1 | 1.000 |
| channel_reserve+ndce | = (no move) | 18.3 (+5.1, 0/3) | = | 18.4 (-14.3, 3/0) | 0 | 8.0 / 1.0 | 1.000 |
| push_blockers+ndce | - | = (no movable blocker) | - | 20.2 (-12.5, 3/0) | 0 | 10.0 / 0 | 1.000 |
| all+ndce | - | 15.0 (+1.7, 1/2) | - | **13.0 (-19.7, 3/0)** | 0 | 49.3 / 19.3 | 1.000 |
| rails_whole+rwr+z | 0.0 | 1.8 | 0.0 | 31.2 | 0 | - | - |
| escape_room+rwrz | = | = | 0.0 | 27.7 (-3.5, 3/0) | 0 | 2.4 / 0 | 1.077 |
| face_partner+rwrz | 0.25 (+0.2) | 3.0 (+1.2, 1/1; 1 DRC error) | 0.3 (+0.3) | 25.7 (-5.5, 3/0) | 0 | 37.9 / 20.1 | 1.000 |
| channel_reserve+rwrz | = | 8.0 (+6.2, 0/2) | 0.0 | 23.0 (-8.2, 3/0) | 0 | 8.0 / 1.0 | 1.000 |
| push_blockers+rwrz | - | 0.6 (-1.3, 1/0) | - | **13.5 (-17.8, 3/0)** | 0 | 11.9 / 0.2 | 1.000 |
| all+rwrz | - | 4.2 (+2.3, 1/1) | - | 27.1 (-4.1, 2/1) | 0 | 49.3 / 19.3 | 1.000 |

`=`: the pass moved nothing (or 0.1 mm); where routed (dense_cross, ldo_sot23) the metrics equal the control's, on
buck_tssop not routed. `-`: not run.
Outline unchanged and 0 courtyard overlaps on every placement (the mover's check; KiCad's DRC on the routed boards
agrees: no courtyard error). Hot loops: the brief's commutation cells on obd_u301 (`cell:buck:U301` through C104,
`cell:boost:U301` through C312), else its input / output decap loops; the largest ratio is `escape_room`'s boost loop
(C312 moved 0.6 mm, 1.077); face_partner shortens obd's buck loop to 0.33 x (C104 moved 14 mm to the VBAT pins).
No bench board has an intent file, so no relation is checked. Per-seed rows and the placement table:
`report.py --base nd_corridor_end --arms ...+ndce` / `--base rails_whole+rwr+z --arms ...+rwrz`.

1. obd_u301 is the board where placement holds width: every arm narrows less there with both routers (3/0 in 8 of 10
   arm x router cells, 2/1 in the other two). On the generated boards the parts are already apart (P1 finds no part in a box on buck_tssop
   and dense_cross; P4 moves one resistor 1 mm on dense_cross); any move there changes the routes and costs width
   (P2 +6.8 / +10.3 with ndce, P4 +5.1 / +6.2 on dense_cross from R2 moved 1 mm). Gate a placement pass on need.
2. What each arm frees on obd_u301 (blocker analysis, mean mm of too-narrow stretch beside each obstacle over the
   seeds): VBAT is held by L301's pads (L301 sits between J1 and U301's VBAT pins: 3-11 mm beside L301.1 / L301.2 in
   P1 and P4); P2 moves L301 under U301 (pad 1 below SW1's pin 18 side, pad 2 below SW2's pin 3 side) and C104 to the
   VBAT pins, and VBAT drops to 2.9 (ndce) / 1.5 (rwrz). BB_SW2 is what is left: after P2 it is held by SW1 copper and
   C304 (BB_SW1/BOOT1) and by VBUS / BB_EN tracks, because the SW2 net still has to reach C305.2 (the BOOT2 cap on the
   pins 15/16 side): the LTC3115's bootstrap pins sit across the package from SW2, so one SW2 leg must cross the
   package. P3 attacks the stretches the router actually left (GND tracks and escape vias, C307, L301.1) and is the best
   single arm with rwrz.
3. P3 keeps the best of up to 4 routes, which is a selection on the measure. Without it (round 1 only, the first
   re-placement): ndce 14.1 / 25.2 / 27.9 = 22.4 (-10.3 vs control), rwrz 31.6 / 6.7 / 24.3 = 20.9 (-10.3). Rounds 2-3
   vary by seed (ndce s3 28.2, 43.6): pushing parts by blockers does not converge; it re-shuffles where the router
   necks. Its cost is 3-4 routes per board (wall 178 s ndce, 379 s rwrz).
4. `all` (P2 + P1 + P4) is the best ndce arm on obd_u301 (13.0, -19.7: BB_SW2 7.1, VBAT 3.6, the rest <= 1.2 mm) but
   with rwrz BB_SW2 grows to 22.3 (VBAT 1.5): the moved parts take the room the grid router's whole-tree SW2 needed.
   Its placement cost is the largest: 10 parts, 49 mm summed displacement, L301 moved 13 mm and turned.
5. The placer's own form (setting `power_room` 1, P1 as a soft annealer term like escape_band 1, `power_room.escape_grid`):
   haslam's placer on obd_u301 from scratch (90 s, seeds 1-2, with and without the term) leaves no part in any escape
   box either way, with hot loops of 11-13 mm against the bench placement's 42 / 14 mm: the bench placement (the
   routed obd-solar positions) is the problem, not something haslam's placer would make. The term is off by default.
6. To take to the corpus: a placement pass needs a placement worth fixing, so not as a default on placed boards. On
   haslam-placed boards, run P2 (`face_partner`, partner facing) gated on a small power pin whose partner's approach is
   blocked (cost drop >= 20 %), then the router arm; P4 and P3 only as diagnostics (P4 hurts where there is room, P3
   costs routes and selects). Watch completion and hot-loop length; neither moved here.

## Selective necks (branch `width/selective-neck`, seeds 1-3, `--time 120`)

`power_copper --neck selective` (default stays `all`): a small two-terminal part's lands keep their neck only when the
copper power copper would give them unnecked fails the tombstone judge (`haslam/src/haslam/route/tombstone.py`, the
`judge()` that `tombstone_check.py` now loads, so rule and check cannot drift). Per round: plan the vector copper dry
(`grow_vector(dry=True)`) with the parts decided so far necked, predict each land's attachment (a planned piece over the
pad centre: solid, thermal when hand soldered; an existing fill over it: solid, touching it: thermal; the routed
tracks ending in it), neck the parts the judge flags; stop when a round adds none (2 rounds on every bench run). Vector
mode only (widen mode keeps every neck). Arms `rwrz+neck_all|none|selective`: `rails_whole+rwr+z` with that option;
the routed boards before the post-pass are the same per board and seed (neck mm, deficit identical across arms).
`run_arm.py` now also runs `tombstone_check.py` (KiCad's Python, `HASLAM_KICAD_PYTHON`) and `land_entry` (copper width
on a ring 0.25 mm outside each land of a 0201-0805 two-terminal part, summed per board); `--rescore` re-scores
finished runs without routing.

| arm | tombstone warnings (12 runs) | from a pour / from tracks | land entry mm (mean / board) | copper mm2 (mean) | necked parts | DRC errors, open |
|---|---|---|---|---|---|---|
| rwrz+neck_all | 63 | 0 / 63 | 29.7 | 272.1 | all 159 | 0, 0 |
| rwrz+neck_none | 55 | 32 / 23 | 42.1 | 299.6 | 0 | 0, 0 |
| rwrz+neck_selective | **51** | **0** / 51 | **38.7** | 289.1 | 59 of 159 | 0, 0 |

Per board (warnings / land entry mm): buck_tssop all 21 / 25.6, none 18 / 31.5, selective 18 / 28.4; ldo_sot23 3 / 32.8,
3 / 50.0, 3 / 48.3; dense_cross 20 / 27.7, 17 / 38.7, 17 / 35.4; obd_u301 19 / 32.8, 17 / 48.0, 13 / 42.6. Every post-pass
kept by the DRC gate, none reverted a zone. `report.py --base rwrz+neck_all --arms rwrz+neck_none,rwrz+neck_selective`.

1. Selective recovers 73 % of the land width that necking costs (entry 29.7 -> 38.7 of 42.1 mm) and 62 % of the poured
   area, with fewer tombstone warnings than either: no warning comes from a pour (none: 32), and 12 track warnings of
   `all` disappear (C6, C104, C303 kinds: a decap between two poured nets, which `all` leaves with a thin track on one
   side against a board pour or a wider track on the other; poured on both sides it is symmetric).
2. Every warning left under selective is the router's: a class-width track (1.5-4.5 mm, rails_first) into one land of a
   0603/0805 against a 0.2-0.5 mm track into the other. Power copper never narrows a routed track, so no neck setting
   moves these; they belong to the router's pad entry (pad_entry / rails_first).
3. Cost: one or two dry vector plans more (obd_u301: power_copper 6 -> 11 s).

## Land balance (branch `width/pad-balance`, seeds 1-3, replayed)

`rwrz+neck_selective+balance`: the control, then post step `balance` (`haslam.route.pad_balance`: the physics
tombstone judge at the board's declared reflow ramp, 3 K/s when undeclared; for each failing part the least-copper of
a neck at the heavy land, a widening or a same-net patch at the light land, or a neck with either, sized to 0.75x the
allowance with the low-conductivity body variant; else a `land_unbalanced` hazard). New measures on every run:
`tombstone_physics` (tombstone_check `--model physics`) and `balance` (pad_balance's judge: ratio and physics warnings
with tracks followed outward, at the declared ramp and at 1 / 2 / 3 K/s, worst dT / allowed). `balance_replay.py
SRC_RESULTS BOARD SEED` copies a finished control run and runs only the balance step on its board (the queue here could
not run re-routes; the routing is deterministic per seed). Physics warnings at 3 K/s 24 -> 8 (16 remedies: 2 necks,
2 patches, 12 combos; 8 hazards where every remedy hits other copper), ratio 51 -> 47, copper removed / added 21 / 23
mm^2; DRC 0, unrouted 0, width_check unchanged. Table, model, settings sweep and caveats: [tombstone-land-balance](../../../../docs/research/routing/tombstone-land-balance.md#b5-bench-rwrzneck_selective-vs-balance-power_width_bench-seeds-1-3---time-120).

## Haslam-placed arms (branch `width/placement-approach`; obd_u301 probes only, bench not run)

`place_arm.py ROUTER_ARM ...`: place the board from scratch with `haslam place` (HASLAM_BUDGET=work, 60 nominal s,
seed = the run's seed; the same work on any host load, so a placement is a function of board, settings and seed),
then route it with ROUTER_ARM's command; `--place-set K=V` sets a placer setting (the project's HASLAM_K text
variable), `--repair N` runs `haslam.route.power_repair` on the routed board with the bench's width_check as its judge.
Placements are cached in `results/_placed/` (env PWB_PLACE_CACHE), so the router arms of one setting and seed route the
same placement. `placement.json`: hot loops of the bench placement (`loops_before`) and of the placed board.

| arm | placer | router | after routing |
|---|---|---|---|
| `hp+rwrz`, `hp+ndce` | haslam, defaults (control) | rails_whole+rwr+z, nd_corridor_end | - |
| `hpa+rwrz`, `hpa+ndce` | + `power_approach=1` | as above | - |
| `hp+rwrz+rep`, `hp+ndce+rep`, `hpa+rwrz+rep` | as above | as above | power_repair, <= 4 tries |

Mechanisms (both off by default; option-gated):

1. `power_approach` (placer setting; `haslam.place.power_room.ApproachTerm`, `pipeline._power_approach`): after the
   anneal, a second anneal from the legal annealed state at 0.05 x the start temperature (`power_approach_t0`),
   legality at its final weight, 400 moves per part (`power_approach_moves`), with P2's approach cost added: per small
   power pin, the segment from its escape point to the partner's nearest same-net pad, length + 3 x its length inside
   other-net pads grown by w/2 + c and other courtyards, pad geometry only; weighted by class width / widest class (the
   current proxy) and priced as `power_approach_w` (1) physics structures per 5 mm. Blockers seen: the pins' owners and
   partners, the physics parts and hot-loop members. Hot commutation and decap structures carry a barrier (50 x the
   cost ratio above 1.1, `WithApproach`), hot loops (`hot_loops(decaps=True)`) another. Kept only when legal, the
   approach drops >= 20 % and 1 mm, and no hot loop grows > 1.1 x, by pad-centre length or by the physics value
   (nH); else the annealed state stands (the control's placement, bit for bit: hpa+rwrz s2 = hp+rwrz s2).
2. `power_repair` (`python -m haslam.route.power_repair ROUTED OUT --placed P [--judge CMD]`): per necked power net,
   worst first, one move per try: the net's partner faced to its small pins (P2 restricted to the net), else its
   worst movable blocker pushed off the neck's corridor (Mover); the nets on moved parts ripped (a zoned net only
   within 1.5 mm), the ripped power nets re-joined at class width by the critical grid router, the rest by
   `incremental.route_open` (only the items Freerouting adds are taken: its session rounds the fixed wiring by
   0.001 mm, which put 13 clearance errors on U301's pins), then the bridge's last mile; kept only when no unconnected
   item, error type, judge failure or hot loop (> 1.1 x the placed board's, decap loops included) gets worse and neck mm
   drops >= 0.5 mm or a judged net passes. power_copper zones are taken off for the tries and drawn again on a kept
   result, which is gated again against the input.

Probes (obd_u301, `--time 120`; the bench rows need the queue, see 3):

| run | seed | neck mm | too narrow mm per power net | wc fails | open, DRC errors | buck / boost loop mm |
|---|---|---|---|---|---|---|
| rails_whole+rwr+z, bench placement | 1-3 mean | 31.2 | BB_SW1 0.2, BB_SW2 17.7, GND 0.8, VBAT 12.4, VBUS 0.1 | 4 | 0, 0 | 42.0 / 13.7 |
| hp+rwrz | 1 | 3.9 | BB_SW2 1.8, VBAT 1.4, GND 0.7 | 3 | 0, 0 | 11.5 / 12.7 |
| hp+rwrz | 2 | 41.6 | BB_SW2 28.4, VBAT 8.9, GND 2.7, BB_SW1 1.6 | 4 | 0, 0 | 13.0 / 11.5 |
| hpa+rwrz (refinement kept, approach 29.1 -> 21.9 mm) | 1 | 22.0 | BB_SW2 20.1, VBAT 1.4, VBUS 0.4, GND 0.1 | 3 | 0, 0 | 11.6 / 12.7 |
| hpa+rwrz (dropped: buck cell 1.125 x in nH) | 2 | 41.6 | = hp+rwrz s2 | 4 | 0, 0 | 13.0 / 11.5 |
| hp+rwrz + power_repair, 4 tries | 1 | 3.9 (none kept) | = hp+rwrz s1 | 3 | 0, 0 | = |
| hp+rwrz + power_repair, 4 tries | 2 | **15.8** | BB_SW2 3.3, VBAT 8.9, BB_SW1 1.9, GND 1.7 | 4 | 0, 0 | 13.0 / 11.5 (=) |

1. haslam's own placement is the comparison that matters, and on obd_u301 it varies by seed more than any arm moves
   the bench placement: 3.9 and 41.6 mm (two seeds, same router), against 31.2 on the hand placement; its hot loops are
   11.5-13.0 / 11.5-12.7 mm against 42.0 / 13.7. Seed 3 and the other boards are not run.
2. The placement term lowers the pad-geometry approach (29.1 -> 21.9 mm on s1) but the routed neck rose 3.9 -> 22.0 mm
   (BB_SW2 1.8 -> 20.1): a straight-segment cost does not see where the router's whole-tree SW2 must go (the BOOT2 leg
   across the package, W4.4). One seed: no verdict; it stays off. The gate is what keeps it safe: without the physics
   check the first version kept a placement with the boost cell 1.20 x and the BB_VCC decap 3.4 x in nH.
3. Local repair on s2: one kept try (L301 moved 13.5 mm, same rotation, to face U301.3; C308 and R311 pushed)
   cuts 41.6 -> 15.8 mm (BB_SW2 28.4 -> 3.3) at 0 open, 0 DRC errors, unchanged hot loops, width verdict 4 -> 4 failing
   nets; it adds one track_dangling and one via_dangling warning. On s1 every try was undone: each made the width
   verdict fail BB_SW1 too (3 -> 4), or a VBAT partner move lengthened the buck loop 1.21 x. Cost 2-5 min per board
   (each try: rip, grid rails, Freerouting, last mile, DRC, judge).
4. Not run: the 3-seed bench of these arms on the four boards (hp+ndce, hpa+ndce, the +rep arms; `run_arm.py --all
   --arms hp+rwrz,hp+ndce,hpa+rwrz,hpa+ndce,hp+rwrz+rep,hp+ndce+rep,hpa+rwrz+rep`). This host's haslamq preempts every
   job at once ("free memory 14.5G < 28.0G": `emergency_floor_gb` 28 on a 16 GB machine), and heavy jobs may not run
   outside the queue.

## Width sweep arms on the newest fork (branch `claude/peaceful-albattani-335h28`, seeds 1-3, `--time 120`)

Fork 37b1a8b (the pinned build) + [`freerouting-patches/0002-width-sweep-and-corridor.patch`](../freerouting-patches/README.md)
(the fork's `width/neck-rewiden` branch, the 0001 corridor ported, and an end-of-job width sweep), built as
`haslam-freerouting-fork-lab-ws2`. Settings reach Freerouting through `HASLAM_FR_EXTRA` (bridge `fr_extra`), on the
production bridge defaults (`prod`: power_boards gate, so start_necked off and the pin neck on). `lab0` (the patched build,
every new setting off) routes byte-for-byte as `prod` on all 4 boards (d 0.0). Report: `report.py --base prod`.

| arm | settings | d neck mm vs prod | d share_neck | d unrouted | d DRC errors | better/worse | wall s |
|---|---|---|---|---|---|---|---|
| ws1 | `width_sweep=1`: after routing and optimisation, every trace narrower than its class re-widened in place (NeckRewidener: per 0.1 mm piece the widest of class, 3/4, 1/2 that clears), except within 2 mm of an open connection's airline | -3.0 | -0.046 | 0 | 0 | 6/1 | 27 |
| ws2 | `width_sweep=2`: ws1, then each still-narrow trace (longest first) re-inserted at class, 3/4, 1/2 width with push-and-shove; undone if a nearby net gains an open connection or a 3 mm region gains a clearance violation | -3.1 | -0.046 | 0 | 0 | 6/0 | 28 |
| rw | `neck_rewiden=true`: the fork's per-connection re-widen | -8.1 | -0.097 | **+1** | 0 | 8/1 | 29 |
| steps | `neck_steps=0.75,0.5`: the necked retry tries 3/4 and 1/2 class before the neck | -0.6 | -0.015 | 0 | 0 | 2/3 | 33 |
| ws2+steps | | -2.7 | -0.049 | 0 | 0 | 6/3 | 32 |
| cor | `neck_corridor_um=2000`: the necked retry first searches with the class width beyond 2 mm of the pins | -2.8 | -0.049 | **+1** | 0 | 6/1 | 29 |
| cor+ws2 | | -4.2 | -0.056 | **+1** | 0 | 7/1 | 27 |
| **cor+ws2+steps** | all three | **-7.8** | -0.099 | 0 | 0 | **12/0** | 34 |
| cor+rw+ws2+steps | + rw | -7.7 | -0.112 | **+2** | 0 | 8/1 | 55 |
| cor+ws2+steps+lm | + `HASLAM_LM_WIDTH_STEPS=0.75,0.5` (haslam's last mile tries 3/4, 1/2 class before the minimum) | -5.2 | -0.081 | 0 | 0 | 9/3 | 35 |

1. Sums over 12 board-seeds (unrouted, DRC errors) and means (neck mm, share_neck); better/worse: |d neck| > 0.5 mm.
   No arm adds a DRC error. The per-connection re-widen (`rw`, and in `cor+rw+ws2+steps`) again costs completion on
   obd_u301 (dead-ends-2611d.md s16); the corridor alone does too (as `nd_corridor` above).
2. `cor+ws2+steps` is the only arm better on every board-seed at no completion cost: the steps and the corridor give the
   necked retry a wider route, the sweep widens what is left once nothing else needs the room. obd_u301 BB_SW2 is
   still 21.7 mm below class (prod 26.6): the blockers named in "Fork neck arms" item 4 stand.
3. The shove (ws2 over ws1) keeps little: by the end the narrow traces sit between other nets' copper and pads.
4. The sweep now also runs when the job times out (15 s cap inside the scheduler's 30 s grace, else 120 s); before
   that fix (build `-lab-ws`, used for the rows without `+rw` / `+lm`, whose jobs all completed) a timed-out job kept
   its necks.
5. `-j 2` and the bridge's Freerouting slot: this host has one slot (HASLAM_FR_SLOTS from RAM), so two runs at once
   wait for each other (up to 22 s here, every job still completed). On `solar_ups` the wait took 313 s of a 360 s
   router share (5 s Freerouting job, 207 unrouted): run big boards with `-j 1`.

`solar_ups` (this session's design, 123 parts, 285 connections, 142 x 109 mm, the haslam placement of size attempt 2 with
its routing stripped): Freerouting times out in every arm with ~110 connections open and the last mile joins most of
the rest, so neck mm follows completion (more joins, more necks), not the router's width settings. Single runs, two of
them overlapped with other runs (CPU contention): inconclusive, the full-layout A/B in the design's FRICTION.md F26
is the test on that board. The last-mile steps (`+lm`) left 81 open against 36 there: on a board the last mile
finishes, a join tried at three widths costs time the other joins need.

## Sources

- Mechanism and corpus numbers: [power-net-track-width W2, W9, W10](../../../../docs/research/routing/power-net-track-width.md).
- Placement arms: `haslam/src/haslam/place/power_room.py`, `push_blockers.py`.
- Measures: `haslam/src/haslam/route/width_human.py`, `tools/research/llm-design/synth/scripts/width_check.py`.
