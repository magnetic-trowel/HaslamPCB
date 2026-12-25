# Benchmark harness (haslambench)

Scope: what `bench/` (package `haslambench`) does: pipeline stages, score v2 integrity, adapters, qualification yield, first Freerouting baseline. Not here: metric definitions -> [quality-metrics.md](quality-metrics.md); benchmark recipe and plans -> [benchmark-plan.md](benchmark-plan.md); public benchmarks -> [benchmarks.md](benchmarks.md).
Keys: haslambench, bench/, harness, manifest, fetch, prepare, qualified, split A B C, route task, place task, score v2, transplant-routing, transplant-placement, integrity, valid, clean, completion, wl_ratio, via_delta, legal, hpwl_ratio, probe route, @1, @k, best-of-k, adapter, --command, bubblewrap, bwrap, freerouting, freerouting-stock, reference, noop, ENV_DEPENDENT_CHECKS, test_redteam.py
Tags: [M] measured by our harness.

## Harness invariants
1. `bench/` holds `haslambench`, a stdlib-only Python harness: manifest → fetch at pinned commit → convert to KiCad 10 → qualify → route/place tasks → adapter × k attempts → independent `kicad-cli` scoring → @1/@k report ([bench/README.md](../../../bench/README.md)).
2. **No method scores itself; only allowed changes count.** Since score v2 (now `SCORE_VERSION` 14; versions in [bench/README](../../../bench/README.md#scoring)) the scorer rebuilds each board from the task input plus the method's tracks, vias and added zones (route) or footprint poses (place), installs the reference rules, and runs DRC in a fresh process. Any other change (rules, outline, keepouts, pads, layers, nets, locked parts) is detected and makes the result invalid.
3. External methods run in a bubblewrap sandbox with no network and no view of reference layouts. `bench/tests/test_redteam.py` holds the cheats this must catch.
4. Built-in adapters (`adapters.py`): `reference` (human), `noop`, `freerouting` (DSN/SES with the documented pitfalls fixed; runs the pinned fork, the control), `freerouting-stock`, `human-freerouting` (Freerouting on the human placement, the joint baseline); any external tool plugs in through `--command`.
5. A router's own log is not a score: Freerouting claimed "0 unrouted, 1 violation" where KiCad found 2 unconnected and 2 clearance errors.
6. Use this harness as the agent's verification loop too ([evaluation-stack](evaluation-stack.md)), but outside the agent's write scope ([trust-requirements](../workflow/trust-requirements.md)).

## Qualification yield and first baseline
- KiCad 10.0.7 [M]: 112 of 297 manifest boards qualify. By layers: 2-layer 74/138, 4-layer 28/101, 6+ 10/54. Four boards timed out at 900 s DRC. List: `bench/suites/qualified-kicad-10.0.7.txt`.
- First Freerouting 2.5.0 baseline [M] (k = 1, 600 s, 4-core container; historical: the `freerouting` adapter now runs the pinned fork, `bench/freerouting.ref`), clean pass on the qualified boards:

  | Split (boards) | Stock | With adapter fixes |
  |---|---|---|
  | A (13) | 0.31 | 0.62 |
  | B (20) | 0.25 | 0.35 |
  | C (79) | 0.04, with 22 timeouts | not run |

- Stock failures were dominated by DSN translation losses, not routing failures: automatic neck-down below the board's minimum width; missing copper-to-edge clearance; netclass widths below the board minimum.

## Pipeline stages
| Stage | What happens | Code |
|---|---|---|
| Manifest | One JSON line per board: repo, 40-hex commit, path, licence, sha256, stats, tags. Boards are never redistributed | `manifest.py` |
| Fetch | Raw download (GitHub/GitLab) or shallow git fetch of one commit; sha256 verified; sibling `.kicad_pro`/`.kicad_dru` fetched too | `fetch.py` |
| Prepare | `LoadBoard`/`SaveBoard` to KiCad 10. **Qualified** = human layout has 0 unconnected and 0 error DRC. Split by pads: A ≤ 31, B ≤ 100, C larger (PCBWorld) | `prepare.py` |
| Copper layers (task spec 11) | The task keeps only the copper layers the board uses: inner layers with no copper are cut from the stack, and layers still inside the even stack are forbidden by a board-wide rule area (no tracks, no pours; through vias pass). Evidence must be trusted: complete (or at most 5% open) human copper, or Eagle's 16-layer default. Stackup thickness is preserved | `kicad_scripts/layer_plan.py`, `pcbnew_ops.py restrict-layers` |
| Given copper (task spec 12) | Every task input loses the copper pours and copper graphics on a net with the routing, so a method builds its own planes; kept as given: rule areas, keepouts, copper without a net (logos, text) or on a net no pad carries (it connects nothing), footprint copper, and antenna radiator copper (copper on an RF net with an open end, i.e. joining at most one pad; RF by net name, by an antenna part's pin or pad; never a ground or supply rail). The human reference keeps its pours and qualifies only if they pass as added copper (score v17). Headline task: `joint-fixed`; `route` and `place` are diagnostics | `pcbnew_ops.py _given_copper`, `kicad_scripts/antenna_rules.py` |
| Route task | All tracks/vias and net-carrying pours and copper graphics removed, other zones unfilled, placement kept | `pcbnew_ops.py strip-routing` |
| Place task | Unlocked footprints rotated to 0° and stacked off-board; locked footprints (task spec 2) and footprints carrying Edge.Cuts (spec 5) stay; copper removed. `place-fixed` (spec 7; classifier `kicad_scripts/mech_rules.py`, `RULES_VERSION` 5) also keeps connectors, mounting and user-facing parts at the human pose | `pcbnew_ops.py strip-placement` |
| Run | Private copy per attempt, timeout, resumable, parallel `-j`; kinds `route`, `place`, `joint`, `place-fixed`, `joint-fixed` (joint = place and route from the place input, `score_joint_task`) | `runner.py` |
| Score (route) | Rebuild from input + routing, added copper zones and net copper graphics (`transplant-routing --zones`, score v10, v17; zone rules in the `score.py` docstring and [bench/README](../../../bench/README.md#scoring)); `clean`, `completion`, error counts by type (since v16 the method's own: violations the task input has, matched by item uuid (v18: an unresolved text variable KiCad names no item for, by its text), are `errors_inherited`; a task without a board outline is blocking, never inherited; net-less shorts dropped), `wl_ratio`, `via_delta`; integrity (placement, pad nets, layers, nets, no foreign changes); copy check against the human copper | `score.py`, `pcbnew_ops.py` |
| Score (place) | Rebuild from input + poses and, since score v18, the places and angles of the placed parts' visible Reference and Value labels (`transplant-placement`); `legal` (no courtyard, clearance, edge, hole or keepout errors between footprints; since score v13/v14 errors inside one footprint and between locked parts only are reported as `placement_errors_library` / `placement_errors_locked`, not judged; pads inside outline), `hpwl_ratio`, plus a probe route of the rebuilt board by a fixed router | `score.py`, `pcbnew_ops.py` |
| Severities | `clean`/`legal` use each board's own `.kicad_pro` severities. Since score v11 (v12 in the integrated scorer, which also has added zones and duplicate uuids matched by content), `clean_strict`/`legal_strict` also need no shorts, clearance, hole-clearance, copper-to-edge, courtyard-overlap or rule-area errors, whatever the project says (`STRICT_CHECKS`; a second DRC runs only on boards that downgrade one of them). 184 of 2,454 qualified boards downgrade courtyards, 96 copper-to-edge, 49 clearance, 7 shorts. Results scored before v11 have no strict columns, so baselines must be re-run to compare them | `score.py` |
| Report | @1 and best-of-k (clean, completion, errors, length) per adapter × split, with `cp1_strict`/`cpk_strict`/`legal_strict` when every result has them, and CPU-seconds per attempt; with two adapters, a paired A/B (McNemar, sign-flip, repo bootstrap, Holm, flipped boards, guardrails on boards both arms routed clean, scorer failures set aside) | `report.py`, `stats.py` |

## KiCad-side operations and adapters
- **KiCad-side operations** run in KiCad's own Python as a separate process, with JSON on a private stdout. Two pcbnew quirks:
  - SWIG prints leak warnings on stdout at exit.
  - After `BOARD.Remove()`, zone and bounding-box objects come back untyped. Unfill zones and move footprints before removing tracks.
- **Freerouting adapter:**
  - SWIG `ExportSpecctraDSN`, then the native bundle with `-mt 1 -da --gui.enabled=false`, then strip the SES `(placement …)` block, then `ImportSpecctraSES` ([specctra integration](../kicad/specctra-freerouting-integration.md)).
  - There is no seed flag, so attempts vary `-mp` (`PASS_SCHEDULE`: 10, 20, 30, 15, 25, 40, 50, 60).
  - Board-rule fixes, on by default:
    - `--router.automatic_neckdown=false`;
    - the board's copper-to-edge and hole clearances passed as `--router.*_um`;
    - DSN `(width …)` rules clamped to the board's minimum track width.
  - With edge clearance set, Freerouting still shrinks a few tracks to 75% near the edge, and `router.neck_width_um` does not stop it.
  - `freerouting-stock` runs it as shipped.
- **Environment-dependent checks** (`lib_footprint_issues`, `lib_footprint_mismatch`) are excluded, because they depend on the host's libraries, not the board.

## Next additions
- The Cypress placement protocol ([benchmark-plan](benchmark-plan.md)). Built: PCBWorld D3 import (`haslambench prepare-dir`, [bench/README](../../../bench/README.md#reproducing-pcbworlds-routing-baseline)).
- KiCadRoutingTools and PCBWorld-Engine adapters (not built).
- Intent-track constraint checks ([constraint-ir](../architecture/constraint-ir.md)) (not in `haslambench`).
- Per-board DSN-loss report comparing Freerouting's drc.v1 output with KiCad DRC (not built; haslamres records `unconnected_mismatch` bugs).
- Run long benchmarks on a dedicated host with `-j` = core count; Freerouting runs single-threaded per attempt.

## Open questions

- The human layouts of open boards are not always clean after conversion. Qualification drops them by default; `--all` keeps them.
- `inside` checks pad centres against the outline. Courtyard overhang at board edges is legitimate for connectors and is not penalized.
- Freerouting's neck-down near fine-pitch pads may be configurable; it is untested.

## Sources

- Harness code: [bench/src/haslambench/](../../../bench/src/haslambench/), tests in [bench/tests/](../../../bench/tests/)
- Recipe and metrics: [benchmark-plan](benchmark-plan.md), [quality-metrics](quality-metrics.md), [../routing/pcbworld.md](../routing/pcbworld.md)
- See also [../data/open-board-sources.md](../data/open-board-sources.md).
