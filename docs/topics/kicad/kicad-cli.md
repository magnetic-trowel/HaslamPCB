# kicad-cli on 10.0 vs KiCad 11

Scope: `kicad-cli` subcommands, `pcb drc` flags, the referee command. Not here: DRC JSON schema and keys -> [drc-report-and-repair-loop.md](drc-report-and-repair-loop.md); IPC -> [ipc-api-10-vs-11.md](ipc-api-10-vs-11.md); DSN/SES -> [specctra-freerouting-integration.md](specctra-freerouting-integration.md).
Keys: kicad-cli, pcb drc, referee, --refill-zones, --save-board, --schematic-parity, --exit-code-violations, exit code 5, pcb export specctra, api-server, jobset, pcb import, ManualStepRequiredError, escape hatch, haslam dru-check, silent .kicad_dru drop, exit code 3

## Subcommands by version
| | 10.0.7 | 11.0.0-RC1 adds |
|---|---|---|
| PCB | `pcb drc`; `pcb export` {3dpdf, brep, glb, ply, step, stl, stpz, u3d, vrml, xao; drill, dxf, gencad, gerbers, ipc2581, ipcd356, odb, pdf, pos, ps, stats, svg}; `pcb import`; `pcb render`; `pcb upgrade`. `hpgl` is listed but "No longer supported as of KiCad 10.0"; the singular `gerber` is gone | `pcb export specctra/idf/png/stackup/bom/hyperlynx`, `pcb diff`, `pcb downgrade`; `pcb drc --variant` |
| Schematic | `sch erc`; `sch export` {bom, dxf, hpgl, netlist, pdf, ps, python-bom, svg}; `sch upgrade` | `sch export png`, `sch diff`, `sch downgrade`, `sch import` |
| Libraries | `fp`/`sym` `upgrade` and `export svg` | `fp`/`sym` `diff` and `downgrade` |
| Other | `jobset run` (since KiCad 9: "predefined sets of 'jobs'… plotting, exporting, and running DRC"); `version` | `api-server [--socket SOCKET_PATH] [PROJECT_OR_FILE]` (first commit 2026-03-21); `gerber diff/info/convert`; `project downgrade`; `mergetool`; top-level `import` |

Table read from `--help` of 10.0.7 and of the RC1 image, 2026-12-25 [C]. Sources: [kicad/cli @10.0](https://gitlab.com/kicad/code/kicad/-/tree/10.0/kicad/cli), [@master](https://gitlab.com/kicad/code/kicad/-/tree/master/kicad/cli), [cli.adoc @10.0](https://gitlab.com/kicad/services/kicad-doc/-/blob/10.0/src/cli/cli.adoc) [P].

1. **`pcb import --format` hints (10.0):** `auto, pads, altium, eagle, cadstar, fabmaster, pcad, solidworks`. Allegro and gEDA are not CLI hints although the 10.0 release notes announce those importers [P] ([command_pcb_import.cpp](https://gitlab.com/kicad/code/kicad/-/blob/10.0/kicad/cli/command_pcb_import.cpp)).
2. **`pcb export specctra`:** committed 2026-10-14 as "CLI: Add pcb export specctra_dsn" but registers as `specctra`, not `specctra_dsn` (corrected, VK); undocumented on master; present in 11.0.0-RC1 [C]. **10.0 has no Specctra export** [P] ([command_pcb_export_specctra.cpp](https://gitlab.com/kicad/code/kicad/-/blob/master/kicad/cli/command_pcb_export_specctra.cpp)). Feature-detect it and switch DSN export from the SWIG helper to the CLI when present [I].

## pcb drc flags (10.0; docs byte-identical on master)
Checked against `--help` of 10.0.7; 11.0.0-RC1 adds only `--variant` [C].

`kicad-cli pcb drc [-o OUT] [-D KEY=VALUE]... [--format report|json] [--all-track-errors] [--schematic-parity] [--units mm|in|mils] [--severity-all|--severity-error|--severity-warning|--severity-exclusions] [--exit-code-violations] [--refill-zones] [--save-board] INPUT` [P]

| Flag / behaviour | Effect |
|---|---|
| `--exit-code-violations` | exit **5** if violations, else 0 [C, 10.0.7] |
| zones | not refilled without `--refill-zones`; board saved only with `--refill-zones` **and** `--save-board` |
| `--schematic-parity` | without it, parity is not checked |
| `--severity-all` | without it, excluded items are not reported |
| `.kicad_dru` | read fresh each run; the 10.0 manual: custom rules "will only be applied if there are no errors in the custom rules definitions" (Board Setup) [P]. The older quote "Any errors in the custom rules will prevent the design rule checker from running" ([verification_kicad_and_tools.md](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_kicad_and_tools.md)) does not hold for the CLI |

**A bad `.kicad_dru` is dropped silently on 10.0.7** [M]: one bad token (a `;` comment, a misspelled constraint, function, property, layer or severity, a time unit on a clearance, a repeated constraint, a missing paren or `(version 1)`) and the CLI ignores the whole file, prints nothing and exits 0, so a DRC run is no lint. `haslam dru-check` agreed with KiCad on 50 crafted cases and on all 530 corpus `.kicad_dru` files; KiCad rejects 10 of them on their own boards ([44cebf9](https://github.com/magnetic-trowel/HaslamPCB/commit/44cebf9dfeb55cb103bdf015ec6fee0965e9119a), [32ad4c4](https://github.com/magnetic-trowel/HaslamPCB/commit/32ad4c403bf7b54ecfbdad76185075c58b177189)). 11.0.0-RC1 returns exit 3 (`ERR_INVALID_INPUT_FILE`), "DRC incomplete: could not compile custom design rules.", names the line, and writes no report ([91358c2230](https://gitlab.com/kicad/code/kicad/-/commit/91358c2230)) [C]; not in 10.0.7. Three inputs where the static pass is wrong → [rule language](drc-rule-language-reference.md#check-every-rules-file-before-use).

## Referee command
`kicad-cli pcb drc --format json --schematic-parity --severity-all --refill-zones --exit-code-violations` on a **saved copy** = single source of truth for violations, unconnected items and parity; add `--all-track-errors` in repair loops [I]. **Check every `.kicad_dru` with `haslam dru-check FILE`** (`haslam/src/haslam/board/dru_check.py`) before relying on it; exit 0 clean, 1 errors, 2 could not run [M]:
- Static pass: pure Python, names line, column and fix; vocabulary per KiCad version in `haslam/src/haslam/board/dru_vocab/`.
- KiCad pass: DRC on a probe board with a sentinel rule appended; no sentinel violation means KiCad dropped the file, and each rule is then tried alone to name the culprits. `--board` runs it on the real board (board-specific layer names).
- haslam's rule readers (`haslam.route.rules.build`, `kicad_file.read_rules`) run the static pass and, on an error, use no custom rules, as KiCad does ([c1eadb4](https://github.com/magnetic-trowel/HaslamPCB/commit/c1eadb4)). haslamsynth's `lint_dru` calls `dru_check` too.
- A plain DRC run on a scratch copy (the earlier advice, from VK) cannot detect a dropped file.

 Report schema and the 67 keys: [drc-report-and-repair-loop.md](drc-report-and-repair-loop.md).

## Uses seen in MCP servers
| Use | Detail |
|---|---|
| Rendering | KMS `get_board_2d_view`: PNG/JPG/SVG, 1600×1200 default, base64 inline or path; Konnect: top-view 3D render, no layer selection [P] ([KMS view.py](https://github.com/mixelpixx/KiCAD-MCP-Server/blob/cbb59a6203997f5e916be7e0480d63fe5519134a/python/commands/board/view.py)) |
| Connectivity diff | POA routing harness diffs netlist node sets around every tool call [P] ([testing](mcp-server-testing-practices.md)) |
| Coordinate oracle | drill export + Gerber flashes as transform ground truth (2,970/2,970 pads) → [transform-math-pitfalls.md](transform-math-pitfalls.md) [P] |
| Load check | POA autouse fixture runs `kicad-cli` on every file a test leaves [P] |
| No headless DSN on 10.0 | PRO raises `ManualStepRequiredError` (one-time GUI export) unless `pcb export specctra` is advertised [P] |
| Don't forbid the CLI | POA A/B → [mcp-server-lessons.md](mcp-server-lessons.md#poa-maintenance-mode-ab-2026-10-19) |

Use `kicad-cli` outputs (drill, Gerber, netlist) as test oracles, never a re-implementation [I]. Expose a restricted `kicad_cli` tool (drc, erc, export, render; `upgrade` only on libraries or a copy, since it re-serializes, see [file-format-and-version-hazards.md](file-format-and-version-hazards.md); outputs to a temp dir) instead of forbidding the CLI [I, from MCP].

## Sources
- [verification_kicad_and_tools.md § 1 (#11–12), § 2.9, § 3.3](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_kicad_and_tools.md); [existing_tools_and_apis.md § 1](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/existing_tools_and_apis.md); [kicad_mcp_codebases.md § 1, § 2E, § 4](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/kicad_mcp_codebases.md)
- [cli.adoc @10.0](https://gitlab.com/kicad/services/kicad-doc/-/blob/10.0/src/cli/cli.adoc) ([rendered](https://docs.kicad.org/10.0/en/cli/cli.html)), [KiCad 9.0.0 notes](https://www.kicad.org/blog/2025/02/Version-9.0.0-Released/)
