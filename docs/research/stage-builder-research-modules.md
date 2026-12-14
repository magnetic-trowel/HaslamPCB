<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage builder research modules not on the production path

Scope: the `haslam.stage` modules, research scripts and tests that the power-stage builder line holds outside the production flow: what each group computes, and where the code is. Status: active research line; these modules are not wired into the production flow, and their code is kept at a tag. Not here: the stage modules on the production path -> [stage-integration](../topics/architecture/stage-integration.md), [power-stage-synthesis](../topics/architecture/power-stage-synthesis.md).
Keys: archive/stage-builder-research-j101, stage builder research modules, contact sheet, contact stack, barrel audit, cycle sharing, host portfolio, host menu, port moves, share moves, refill ports, thermal sensitivity, film sheet, copper pair, copper topology, cut routes, copper reserve, copper shield, edge moves, chopped-port voltage, connector export, operating probes, bank comparison, loop screen

**Code:** tag `archive/stage-builder-research-j101` (commit 11d82db042afe4c2b3d0a08f6259e761fcf683cf, 2026-12-14). Use `git fetch origin 'refs/tags/archive/*:refs/tags/archive/*'`, then `git show archive/stage-builder-research-j101:haslam/src/haslam/stage/<module>.py`. The tag also holds 67 research scripts under `tools/research/elastic/` (`stage_*_bench.py`, `stage_*_probe.py`, ...), their tests under `haslam/tests/test_stage_*.py`, and the matching architecture notes under `docs/topics/architecture/`.

## Module groups

| Group | Modules (`haslam/src/haslam/stage/`) | What they compute |
|---|---|---|
| Through-barrels | `barrel_audit`, `barrel_move`, `barrel_opportunity` | signed DC current per via barrel and a zero-sheet cut bound; via and endpoint relocation proposals; finite cooling gain of an added through-barrel on a frozen thermal operating point |
| Contact resistance | `contact_sheet`, `contact_stack`, `contact_mesh`, `contact_envelope`, `contact_heat`, `contact_temperature`, `contact_closure`, `film_sheet`, `plated_feed`, `stack_refill` | DC sheets with finite specific contact resistance at pads and plated interconnects (single layer and two-layer stack); comparison of refills over convex mixes of drives; energy-conserving transfer of contact heat into the thermal scene and its temperature closure |
| Copper shape edits | `copper_pair`, `copper_states`, `copper_topology`, `copper_exchange` | additive DC copper optimisation for one or two rails in a corridor, screened over operating states; paired zone refill checks |
| Cycle sharing | `cycle_sharing`, `cycle_response`, `cycle_envelope`, `cycle_relief`, `cycle_moves`, `rail_feedback` | periodic current redistribution when local resistances change on fixed metal; first-order electrothermal response at a balanced operating point; parallel-branch candidates for a measured return overload |
| Host portfolio | `host_menu`, `host_portfolio`, `host_frontier`, `host_dual`, `host_probe`, `host_pulse`, `host_screen`, `host_repair`, `host_cuts` | paired checks of a stage inside its host board: independent mandatory checks, confirmed-variant retention, signed path screens, connector pulse sensitivity, pre-route cooling bound, drill proposals on a DC cut basis, demand-split rejection by forced barrel cuts |
| Port and share moves | `port_pose`, `port_cuts`, `pose_contacts`, `pose_review`, `refill_ports`, `joint_ports`, `share_moves`, `neighbor` | eligibility of two-land part translations on fixed metal; contact repricing of a move; full-board port extraction on actual fills; joint mobile electrodes with signed via transfers; move choice under unknown contact sharing; two-rail neighbour audit |
| Thermal derivatives | `thermal_sensitivity`, `heat_headroom` | signed cooling derivatives of stage and routed-board thermal scenes; remaining dissipation for a given heat distribution |
| Cut routes | `cut_routes` | fixed-pose alternatives for forced via cuts |
| Copper reserve and shield | `copper_reserve`, `copper_shield` | reserved free space per net and layer with additive zone proposals; return-pour proposals for a switching cell from two Maxwell excitations or an image-current front; port R/L of a bank on a `BoardMesh` |
| Switch-edge screen | `edge_moves` | switch-edge energy terms of a pixel edit (`EdgeScreen`, `EdgeCost`, `ChargePatch` capacitance by local charge relaxation), matched refills across meshes, edge overshoot of a damped loop |
| Chopped-port voltage | `cycle_voltage` | finite-edge chopped-port AC voltage bound with panel-error refinement; series-L probe and comparison; through-via partial inductance on the pattern basis |
| Connector export | `thermal_export` | repeated-contact aliasing, full-output connector stress plan, asynchronous buck host diagnostic, parallel-copper overlays |

Functions removed from modules that stay on the production path (same tag, same files):

| Module | Removed functions | What they compute |
|---|---|---|
| `builder` | `band_peak`, `operating_case`, `evaluate_bank`, `comparison`, `electrical_guard`, `shared_field`, `phase_envelope`, `host_replay` | per-case bank impedance peak and ripple, two-pitch screened comparison of two snapshots, the loop guard, shared-bank field and phase envelope, host replay adapter |
| `impedance_search` | `tones`, `challenge` | single-tone section stress over DC; minimax menu search over cases |
| `operating_cases` | `probe`, `envelope`, `thermal_environment`, `assess`, `rank`, `compare`, `compare_envelopes`, `winding`, `check_widths`, `terminal_capacity` | one-factor operating probes over assumed-load intervals and rail ranges, module headroom, nominal/robust ranking, CCM winding and terminal capacity estimates |
| `loop_pose`, `loop_matrix` | `extract`, `response`, `sweep`, `spectrum`, `screen`, `compare`, `guard`, `joint_fields`; `loop_matrix.extract`, `supply_H` | per-bank field extraction and the paired-refill impedance check; feed/return loop extraction and supply mapping |
| `port_moves` | `solve`, `Response`, `resistance`, `SiteBank`, `buck_spectrum`, `contact_map`, `cycle_response`, `rank_poses` | load-dependent ranking on reciprocal DC copper port bases |
| `electrical_moves`, `stage_electrical` | `LoopScreen`, `fit_scales`, `calibrated_loss`, `loop_priority`; `loop_order`, `perturbations` | fixed-excitation pixel loop screen and its calibration; loop-screen ordering of neck proposals; direct-solve pose and via moves |
| `cycle_barrels`, `cycle_export`, `cycle_supply` | `spectrum`, `harmonics`, `response`; `contact_probe`, `feed_offer`; `plated` | harmonic via replay; contact replays and feed width offers; finite-contact rail sheet |
| `host_feeds`, `hosted` | `alternatives`, `choices`, `rank`, `host_paths`, `repeated_contacts`, `propose_feeds`, `planar_trials`; `compare_modules` | alternative module sets, host ranking, feed and drill proposals, physical contact closures |
| `thermal_opportunity`, `exploration`, `corridor_forces`, `broadband`, `stage_flex` | `obstruction_moves`, `fulfillment`, `check_gain`; `with_reference_infill`; `access`, `access_report`; `extract`, `phase_trials`; `recover` | request follow-up after refill; reference infill proposals; exit reach probes; fixed-frequency reduced-model extraction and phase-plan reuse; a final search over the unresolved groups of a saved flex campaign |
