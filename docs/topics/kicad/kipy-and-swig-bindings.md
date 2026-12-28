# KiCad Python bindings: kicad-python (kipy) and legacy SWIG pcbnew

Scope: kipy versions, methods, traps; SWIG `pcbnew` helpers, hazards and the plugins that break in KiCad 11. Not here: IPC capability matrix -> [ipc-api-10-vs-11.md](ipc-api-10-vs-11.md#coverage-matrix); file data loss -> [file-format-and-version-hazards.md](file-format-and-version-hazards.md#silent-data-loss-on-write).
Keys: kipy, kicad-python, PyPI 0.8.0, 0.9.0.dev0, set_net_classes, orientation setter drops 3D models, Footprint3DModel, Track.length, AS_TOKEN_MISMATCH, SWIG pcbnew, deprecated, removed in 11, KiCad 11 smoke check, KiCad 11 migration, scripts that break in KiCad 11, LoadBoard, SaveBoard, ExportSpecctraDSN, ImportSpecctraSES, WriteDRCReport, ZONE_FILLER segfault, ZONE_FILLER hang, tstamp 0, ActionPlugin, ADR-0007

## kicad-python (kipy)
| Item | Value |
|---|---|
| License | MIT; relicensed from GPLv3 on 2025-02-02 (commit 7b8a97f7) so plugins would not be "tainted" [P] ([issue #9](https://gitlab.com/kicad/code/kicad-python/-/work_items/9)) |
| Releases | 0.1.0 2024-12-21 · 0.2.0 2025-02-19 · 0.3.0 03-29 · 0.4.0 07-08 · 0.5.0 10-13 · 0.6.0 2026-03-15 · 0.7.0/0.7.1 04-17/18 · **0.8.0 08-30** (latest PyPI) [P] ([PyPI](https://pypi.org/project/kicad-python/)) |
| Requirements | `protobuf<6,>=5.29`, `pynng<0.10,>=0.9`, `jsonschema`, Python ≥3.9; `KiCad.check_version` checks compatibility [P] ([PyPI JSON](https://pypi.org/pypi/kicad-python/json)) |
| main | 0.9.0.dev0, "Production/Stable" classifier; latest commit 2026-09-23 adds net-class assignments; can auto-launch `kicad-cli api-server` (KiCad 11) [P] |
| `Board` in 0.8.0 | footprints, tracks, vias, zones, pads, nets; by-net, by-netclass, connected items (KiCad ≥10.0.1); `refill_zones`, `interactive_move`, `flip_items`, `hit_test`, `get_stackup`, pad polygons, commits, `run_action`, save/revert/`get_as_string` [P] |
| main-only, needs KiCad 11 | `get/set_design_rules`, `get/set_custom_design_rules`, `place_footprint_from_library`, `import_netlist`, `export_*`, `open/create/close_document`, net-class assignments (corrected, VK) [P] |
| main-only, server side already in 10.0 | `set_net_classes` (10.0 serves `SetNetClasses`; with 0.8.0 send raw protobuf); the 8 variant commands are not wrapped in 0.8.0 [P] |
| Examples | `move_footprints.py`, `create_zone.py`, `round_tracks`, `design_rules.py`, `check_for_testpoints.py`, `headless.py`, `jobs.py`, `layer_indicator` [P] |
| Docs | [docs.kicad.org/kicad-python-main](https://docs.kicad.org/kicad-python-main/) |
| License wrinkle | stray GPL header in `kipy/proto/common/types/__init__.py`; 11 of 17 generated `*_pb2.pyi` stubs in 0.7.1 carry GPL headers ([issue #134](https://gitlab.com/kicad/code/kicad-python/-/work_items/134), open); irrelevant for our GPL code [I] |

Depend on kipy from PyPI; gate features on the released version and KiCad point release, not on main [I].

## kipy traps found by MCP servers
[P]
1. **0.8.0 `FootprintInstance.orientation` setter drops every 3D model:** it "rotates the footprint's fields, pads, text, zones and shapes, then rebuilds `definition.items` from only those types — every `Footprint3DModel` is dropped, even when the angle is unchanged". KMS snapshots and re-attaches the models and pins it with a tripwire test ([KMS ebc2ed1](https://github.com/mixelpixx/KiCAD-MCP-Server/commit/ebc2ed15691d183e25e7eb815f37b5b6a9ec3909)); PRO hit it four weeks later (#1325, [3659ceb5](https://github.com/oaslananka/kicad-mcp-pro/commit/3659ceb5e7ee9c7ef73e53cc0cad2ca70bbd5dde)).
2. **`Track.length` is a method;** mocks modelled it as an int, so "the mock could only fail in the way its author expected" ([PRO 30d02c76](https://github.com/oaslananka/kicad-mcp-pro/commit/30d02c76b74b95ab83d588d43cbbf33630014e7f)).
3. **Token loss:** a TTL expiry discarded the authenticated client and its per-instance token; the old transaction "could … silently reconnect to a newly started KiCad process" and stage a mutation there. Treat `AS_TOKEN_MISMATCH` as a break in session continuity.

Never call kipy whole-object setters on a user's file; use native IPC operations (e.g. `FlipItems`) or a byte-preserving splice; snapshot and re-attach 3D models if an orientation write is unavoidable [I, from MCP]. Never rely on mocks; test against real KiCad ([testing](mcp-server-testing-practices.md)) [I].

## SWIG pcbnew
- **Status:** "Deprecated as of KiCad 9.0… The current plan is to remove the SWIG bindings in KiCad 11.0"; "a raw binding layer over KiCad rather than a true API"; "unstable" between majors [P] ([dev-docs](https://dev-docs.kicad.org/en/apis-and-binding/pcbnew/)). Removed in 11.0.0-RC1 ([smoke check](#kicad-1100-rc1-smoke-check)).
- **10.0 stand-alone helpers:** `LoadBoard`/`SaveBoard`, `ExportSpecctraDSN(BOARD*, path)`, `ImportSpecctraSES(BOARD*, path)`, `WriteDRCReport(board, file, units, …)` [P] ([pcbnew_scripting_helpers.h](https://gitlab.com/kicad/code/kicad/-/blob/10.0/pcbnew/python/scripting/pcbnew_scripting_helpers.h)). 10.0.6 fixed DSN-export quoting, duplicate-reference and layer-name bugs.

| Hazard | Detail [P] |
|---|---|
| `SaveBoard` | "is not a reformat: it drops data" → [file-format-and-version-hazards.md](file-format-and-version-hazards.md#silent-data-loss-on-write); never let pcbnew re-serialize a user's file |
| `SaveBoard` = connectivity + the plain writer | runs `BuildConnectivity` and `SynchronizeNetsAndNetClasses`, then `PCB_IO_MGR::Save(KICAD_SEXP)`; `LoadBoard` builds connectivity after `PCB_IO_MGR::Load`. The connectivity step re-nets copper; the writer itself still sorts items into `std::set`s, so its de-duplication applies to both ([pcbnew_scripting_helpers.cpp @10.0](https://gitlab.com/kicad/code/kicad/-/blob/10.0/pcbnew/python/scripting/pcbnew_scripting_helpers.cpp), [pcb_io_kicad_sexpr.cpp @10.0](https://gitlab.com/kicad/code/kicad/-/blob/10.0/pcbnew/pcb_io/kicad_sexpr/pcb_io_kicad_sexpr.cpp)) [P] |
| `.kicad_pro` overwrite | pcbnew writes a possibly stale project model on every save; KMS restores `net_settings` with `preserve_project_settings()` |
| Zone fill | "Calling `ZONE_FILLER` via SWIG causes segfault" ([KMS KNOWN_ISSUES](https://github.com/mixelpixx/KiCAD-MCP-Server/blob/cbb59a6203997f5e916be7e0480d63fe5519134a/docs/KNOWN_ISSUES.md)) |
| Zone fill never returns (10.0.7) | overlapping zones of different nets with one priority **and** one uuid (`(tstamp 0)`, KiCad 4 and older) each wait for the other: `ZONE::HigherPriority` is false both ways, neither fill starts, and `ZONE_FILLER::Fill` and `kicad-cli pcb drc --refill-zones` poll at ~0% CPU ([zone_filler.cpp @10.0.7](https://gitlab.com/kicad/code/kicad/-/blob/10.0.7/pcbnew/zone_filler.cpp)) [M]. haslam fills through `kicad_scripts/zone_ties.py`, which breaks such ties; a helper that stops working is stopped and named (`haslam.proc.StallWatch`) |
| Proxy decay | a `BOARD` proxy can lose its methods after some sequences (`delete_trace` + auto-save); `open_project` kept reporting success ([KMS f65eaf2](https://github.com/mixelpixx/KiCAD-MCP-Server/commit/f65eaf2798c642eb174af2ace6a9c7e8d2753ec8)) |
| Boolean returns | `ImportSpecctraSES`/`ExportSpecctraDSN` return `False` on failure; a `!= 0` check accepted it because `False == 0` ([KMS f476a97](https://github.com/mixelpixx/KiCAD-MCP-Server/commit/f476a9794daaa323e9020010b5d09376c680bbd4)). On 10.0.7 a partial SES import still returns success ([specctra](specctra-freerouting-integration.md#kicad-side-dsnses)) |
| Flip order | `Flip()` before `board.Add()` caused "a 30s hang in KiCAD 9" (KMS) |
| No undo | SWIG has no undo and needs a manual reload; IPC has transactions. KMS `place_component` is hybrid: SWIG loads the library footprint, IPC places it |

- **Breaks in KiCad 11:** DeepPCB's KiCad plugin (SWIG `ActionPlugin`); Freerouting's SWIG path ("legacy KiCad SWIG support will be removed in the next release"); KRT's External Plugin; the Freerouting PCM plugin (SWIG runtime) [P].
- **PRO policy:** "There is no SWIG fallback", enforced by `scripts/check_no_pcbnew.py` (ADR-0007) [P].
- **Licence vs longevity:** under GPL-3.0-or-later, linking SWIG is licence-compatible; the problem is that SWIG plugins break in KiCad 11. Keep SWIG strictly in a short-lived helper process for DSN/SES on 10.x: it isolates crashes and segfaults and disappears in KiCad 11 [I].

## KiCad 11.0.0-RC1 smoke check
Run 2026-12-24 in the official image `kicad/kicad:11.0.0-rc1` against 10.0.7 on two boards of this repo (`power_width_bench/boards/buck_tssop`, `haslam/tests/data/board/fixture`) [C].

- **`import pcbnew` fails** (`ModuleNotFoundError`; the image holds no `pcbnew.py` and `_pcbnew.kiface` has no Python entry point). kipy is not in the image either. So everything that imports it stops at its first line:

| Where | Files |
|---|---|
| haslam's board layer, used by placement, routing, joint and stage | `haslam/src/haslam/board/kicad_scripts/pcbnew_bridge.py`: all operations (extract, write-poses, resave, export-dsn, import-ses, edit-routing, zone-fills, text-shapes, copper-items, worker) |
| benchmark preparation and scoring | `bench/src/haslambench/kicad_scripts/pcbnew_ops.py`: all operations |
| design pipeline (`tools/research/llm-design/synth/scripts/`) | `sch_to_board.py`, `finish_board.py`, `refill.py`, `silk_refs.py`, `review_render.py`, `tombstone_check.py` |
| embedded in a string | `tools/haslamres/mfg_board.py` (zone refill); start-up probes that then refuse to run: `haslam.board.pcbnew_io`, `haslam.place.writer`, `haslambench/tools.py`, `haslamres.py`, the pipeline's `preflight.py` |
| research tools | `tools/research/`: `kicad-io/` (2), `pnr/kicad_io.py`, `collapse_pour/kicad_dump.py`, `pcbworld/transplant_v9.py`, `routing/` (4) |

- **`kicad-cli` works.** `pcb drc --format json --severity-all --refill-zones` keeps its flags and its JSON keys; unconnected items are equal (37 and 21) and every 10.0.7 violation recurs. New warnings: `line_width` (44; silkscreen under the board's minimum) and `copper_outside_board` (3). Counts of warnings are not comparable between versions; no error count changed.
- **DSN export needs no Python:** `kicad-cli pcb export specctra`. Its output differs from 10.0.7's `ExportSpecctraDSN`: a zone is `(wire (polygon ...) (type protect))` instead of `(plane NET (polygon ...))`, the board edge adds keepouts, and rounded pads carry the exact radius. A router tuned on the old text sees another board: re-measure, do not assume.
- **No `kicad-cli` SES import**; it needs the IPC call ([DSN/SES](specctra-freerouting-integration.md#kicad-side-dsnses)). `kicad-cli api-server --socket PATH BOARD` starts headless and listens; no call over it was tried.
- **Files:** 11 writes format 20261031, which 10.0.7 refuses to open; `kicad-cli pcb downgrade --target 10.0` gives a file it reads.
- **To port, in order of what it blocks** [I]: `pcbnew_bridge.py` and `pcbnew_ops.py` (each is one process boundary with a fixed list of operations, so callers stay); then the pipeline scripts. Until then the KiCad pin stays on 10.0.x ([STATE](../../STATE.md#versions)).

## Open questions
- Which kipy version first exposes each method against 10.0.x vs 11 nightlies is known only from the proto diff.
- Do kipy 0.9's KiCad-11 methods degrade gracefully on 10.0.x? Not checked.

## Sources
- [verification_kicad_and_tools.md § 1 (#6–7, #10), § 3.2](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_kicad_and_tools.md); [existing_tools_and_apis.md § 1](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/existing_tools_and_apis.md); [kicad_mcp_codebases.md § 1, § 2B–D](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/kicad_mcp_codebases.md); [licensing.md § 1A, § 2](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/licensing.md)
- [kicad-python repo](https://gitlab.com/kicad/code/kicad-python), [kipy board.py @0.8.0](https://gitlab.com/kicad/code/kicad-python/-/blob/0.8.0/kipy/board.py), [@main](https://gitlab.com/kicad/code/kicad-python/-/blob/main/kipy/board.py)
