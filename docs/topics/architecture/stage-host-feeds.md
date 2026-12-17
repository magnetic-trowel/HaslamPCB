<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage host feeds: host audit, module tags and width targets

Scope: `haslam.stage.host_feeds` (delivered-host audit, module tags and input fingerprints) and
`haslam.stage.host_widths` (routing width targets from stated stage scenarios). Not here: AC metrics and the hosted front ->
[stage broadband](stage-broadband.md); fixed-layout operating sweeps -> [stage operating cases](stage-operating-cases.md);
cycle-averaged copper stress -> [stage cycle](stage-cycle.md).
Keys: haslam.stage.host_feeds, signature, check_host, fingerprints, tagged, variant, port_signature,
haslam.stage.host_widths, size,
apply, feed_targets, HASLAM_STAGE_WIDTHS, HASLAM_STAGE_FEEDS, HASLAM_STAGE_ASSEMBLY, HASLAM_STAGE_LAUNCH,
HASLAM_STAGE_MARGIN, HASLAM_PHYSICAL_PAD_BONDS, portfolio_environment, --host-pilots, host-pilot.json,
host-inputs.json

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

## Module tags and pilots

`tagged(module)`: the module with `variant` = first 13 hex digits of SHA-256 over anchor, parts, copper, vias, ports,
lanes, zone_objects. `signature(modules)`: multiset of (name, cells, parts).

Pilots: `stage_synth.py --host-pilots` (fresh synthesis, default work dir) writes each complete pre-feedback module
to `<work>/.../<i>/host-pilot.json` and `host-inputs.json` = `fingerprints(src, out, work)` (SHA-256 of board,
`.kicad_pro`, `.kicad_dru`, intent, `operating.json`, pilots; missing files as `null`).

## Host audit

`check_host(report, modules)` raises unless: no final failures or placement violations; judge has no unconnected,
invalid or counted errors; placed `signature` equals requested with no fallback nets; each placed module keeps its
`variant` and `port_signature` (net, w_mm, current_A, design_current_A) and is not dropped; final status
`connected_after_refill` with no unauthorized vias; every module audited. Returns sorted `unknown_current` nets.

Removed from the production path (code at tag `archive/stage-builder-research-j101`): alternative module sets
(`alternatives`, `choices`), `rank`, feed and drill proposals (`propose_feeds`, `planar_trials`), physical contact
closures (`repeated_contacts`, `host_paths`) and the connector export scenario `thermal_export` ->
[stage builder research modules](../../research/stage-builder-research-modules.md).
