<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage host feeds: module alternatives, host audit, feed sizing and connector export

Scope: `haslam.stage.host_feeds` (alternative module sets, delivered-host audit, ranking, feed and drill proposals),
`haslam.stage.host_widths` (routing width targets from stated stage scenarios) and `haslam.stage.thermal_export`
(signed connector scenarios and parallel-copper overlays). Not here: AC metrics and the hosted front ->
[stage broadband](stage-broadband.md); fixed-layout operating sweeps -> [stage operating cases](stage-operating-cases.md);
cycle-averaged copper stress -> [stage cycle](stage-cycle.md).
Keys: haslam.stage.host_feeds, signature, alternatives, choices, singles, check_host, rank, host_paths, fingerprints,
repeated_contacts, propose_feeds, tagged, variant, port_signature, planar_trials, haslam.stage.host_widths, size,
apply, feed_targets, HASLAM_STAGE_WIDTHS, HASLAM_STAGE_FEEDS, HASLAM_STAGE_ASSEMBLY, HASLAM_STAGE_LAUNCH,
HASLAM_STAGE_MARGIN, HASLAM_PHYSICAL_PAD_BONDS, portfolio_environment, --host-pilots, host-pilot.json,
host-inputs.json, haslam.stage.thermal_export, split_contacts, export_plan, host_cycle, overlay, waveform

## Environment flags read by the router

| flag | read in | effect |
|---|---|---|
| `HASLAM_STAGE_WIDTHS=1` | `elastic/io.py` | `host_widths.apply`: raise net widths to stage output, phase and feed targets |
| `HASLAM_STAGE_FEEDS=<json>` | `host_widths.apply` | extra input-feed targets (below) |
| `HASLAM_STAGE_ASSEMBLY=1` | `elastic/io.py`, `elastic/__main__.py` | load stage pad permissions even without a `stage` intent knob |
| `HASLAM_STAGE_MARGIN=project` | `elastic/io.py` | board margin strokes (`launch.margin_walls`) become keepouts for tracks, vias, pours |
| `HASLAM_STAGE_LAUNCH=1` | `elastic/plan.py` | a lane port with no ordinary mesh entry gets entries from `launch.exposed` (overlapping same-net wall) |
| `HASLAM_PHYSICAL_PAD_BONDS=1` | `elastic/plan.py` `_bonded_groups` | repeated pin numbers count as bonded only through actual copper |

`haslam.elastic.stages.portfolio_environment()` sets all five (`WIDTHS`, `PHYSICAL_PAD_BONDS`, `LAUNCH`, `ASSEMBLY`,
`MARGIN=project`) for one invocation; `hosted.route_host` sets `PHYSICAL_PAD_BONDS`, `WIDTHS`, `ASSEMBLY`.
Each acts only on held stage bodies and their pads (Margin walls: board-wide while a stage is held), so a run
holding no module equals `--stages none`.

## Width targets (host_widths)

1. `apply(board, brief, facts, nets, notes, target_width)`: targets = `output_targets` + `phase_targets` (+ feed
   targets) on a hypothetical trunk on the thinner outer copper layer.
2. `size`: per target with `state == "ready"` and one target per net:
   `width = min(max(full_output_width_mm, target_width(net at max(current, load_A))), power_limits.max_width_mm)`;
   width only rises. `drill_mm` raises `via_drill` and `via_size` by the same delta (annulus kept).
   Ambiguous nets get a note `stage width unresolved on <net>`.
3. `feed_targets(board, cells, loads, layer)`: `HASLAM_STAGE_FEEDS` = `{cell_id: amps}` or
   `{cell_id: {current_A, min_width_mm?, drill_mm?}}`; buck/boost only; the `vin` net must belong to one cell and
   differ from gnd/sw/vout; width = `max(min_width_mm, escape._current_width(amps, layer))`.

## Alternative module sets

| function | yields |
|---|---|
| `alternatives(modules, pilots)` | `release` (no modules), `late` (all), then `early-i-j`: module i replaced by pilot j with equal `signature`, equal escape (net, current) multiset, `interface_complete`, `verification == "isolated_refill"`, distinct geometry |
| `choices(modules, pilots, singles=False)` | the above; with `singles`, each module alone as `single-<name>-<i>` |
| `tagged(module)` | module with `variant` = first 13 hex digits of SHA-256 over anchor, parts, copper, vias, ports, lanes, zone_objects |

Pilots: `stage_synth.py --host-pilots` (fresh synthesis, default work dir) writes each complete pre-feedback module
to `<work>/.../<i>/host-pilot.json` and `host-inputs.json` = `fingerprints(src, out, work)` (SHA-256 of board,
`.kicad_pro`, `.kicad_dru`, intent, `operating.json`, pilots; missing files as `null`).

## Host audit and ranking

`check_host(report, modules)` raises unless: no final failures or placement violations; judge has no unconnected,
invalid or counted errors; placed `signature` equals requested with no fallback nets; each placed module keeps its
`variant` and `port_signature` (net, w_mm, current_A, design_current_A) and is not dropped; final status
`connected_after_refill` with no unauthorized vias; every module audited. Returns sorted `unknown_current` nets.

`rank(row)` -> `None` unless no failure, no unknowns, `hazards == 0`, every screen `nominal` and not over limit,
every heat row `estimated` with `excess_K ≤ 0` and no class-limit breach. Else tuple
`(loop_W, max peak_rise_K, max screen loss_W)` (lexicographic construction priority).

## Feed and drill proposals

`propose_feeds(drives, screens, widths, existing, drills)` for `vin` rows with a nominal screen:
`current_A = max(drive, existing)`; `min_width_mm` from sheet width feedback; when `max_via_util > 1`, smallest
offered drill above the current one with `critical_physics.via_current(d) ≥ current_A` (whole feed through one
barrel). Returns `existing | changes` or `{}`; no credit for unbuilt copper.

`planar_trials(board, drives, screens, scales)`: for `vout` rows over limit, `thermal_export.overlay` zones per scale,
`verified=False`.

## Physical contacts

1. `repeated_contacts(board)`: groups of pads sharing (footprint UUID, number) with pad UUIDs, position, layers;
   `package_tie="unknown"`.
2. `host_paths(board, cell, paths, supply, load)`: closes an isolated (winding, port, ripple) basis at explicit
   (positive, return) pads (buck: port side gets supply); each pad must map to one net; every flow balanced per net.
3. `thermal_export.split_contacts(board, weights)`: on a copy, renames repeated lands `REF.N__probe<j>` with
   fractions in pad order (≥ 0, sum 1, one net); `distribute(flow, mapping)` spreads currents accordingly.

## Connector export scenario (thermal_export)

1. `export_plan(full, facts, cell_id, connector)`: put the cell's typical `I_out_A` as `I_sustained_A_by_rail` on the
   single connector load of `vout`; refuses explicit connector loads and unmatched supply/return.
2. `host_cycle(full, board, fills, facts, *, source, sink, splits, pitch=0.35, budget=14500, sheet_pitch=0.25,
   check_waveform=False)`: one external-diode buck, no other significant loads. Five sheet maps (a, b, a+b, c, a+c),
   then iterate input current `I_in ← I_in − residual/V_in` (≤ 40 steps, |residual| < 1e-6 W) with
   `ΔI = V_in·k(1−k)/(f·L)`, `k = I_in/I_out`, conduction `I²_rms·k·R_on`, winding `I²_rms·DCR`, diode
   `(I_out − I_in)·V_f`, `I²_rms = I_out² + ΔI²/12`. `check_waveform` re-solves two Gauss points per state
   (`waveform`). Returns `state="diagnostic"`, `verified=False`.
3. `overlay(board, net, amps, *, scale=1.04)`: zone tuples for `critical_write.append_items(zones=...)` covering
   unlocked straight tracks of `net` narrower than `scale·_current_width(amps, layer)`; never edits the board.
