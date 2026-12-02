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
nd_rwend, BB_SW2 blockers,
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

## Sources

- Mechanism and corpus numbers: [power-net-track-width W2, W9, W10](../../../../docs/research/routing/power-net-track-width.md).
- Measures: `haslam/src/haslam/route/width_human.py`, `tools/research/llm-design/synth/scripts/width_check.py`.
