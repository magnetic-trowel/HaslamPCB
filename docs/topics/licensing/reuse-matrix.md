# Reuse matrix for third-party code (our code is GPL-3.0-or-later)

Scope: licence and allowed action (IN/DEP/PROC/REF/AVOID) for every third-party component we might reuse; our code is GPL-3.0-or-later ([LICENSING.md](../../../LICENSING.md)). Not here: KiCad/GPL background -> [kicad-and-gpl-ecosystem-notes](kicad-and-gpl-ecosystem-notes.md); gates and notices -> [compliance-checklist](compliance-checklist.md); data licences -> [data-rulepacks-weights](data-rulepacks-weights.md).
Keys: reuse matrix, IN, DEP, PROC, REF, AVOID, Freerouting GPL-3.0-only, POA mcp-server-kicad, Konnect AGPL, GPL-2.0-only, licence drift, TraceMaker licence, porting pin-first search

## Summary rules

1. Allowed and incompatible licence families: [LICENSING.md](../../../LICENSING.md#rules-for-dependencies-and-reused-material); BSL-1.0 is also allowed [P/I]. AVOID rows below are the incompatible ones.
2. AGPL-3.0 (Konnect, reference only): its network clause would reach our HTTP MCP server [P]. Reimplement its patterns (reliability contract, DRC sync, plan revisions) instead [I].
3. Including GPL-3.0-only code (Freerouting) makes that *combined* distribution GPL-3.0; our own files keep "or later". Document that releases bundling Freerouting are GPL-3.0 as a whole [I].
4. Earlier notes flagged items for a permissive or MPL core; those flips are **reversed**: vendoring or forking Freerouting, adopting PCBWorld-Engine, using kiutils, porting KiCad's transform code are allowed again [I].
5. Technical merit, not licence, decides in-process vs subprocess for GPL engines; keep crash-prone or JVM pieces (SWIG, Freerouting, PCBWorld-Engine) in helper processes [I].

## Action key

| Action | Meaning |
|---|---|
| **IN** | may vendor, modify, port or link in-process, keeping notices |
| **DEP** | fine as a dependency |
| **PROC** | run as a separate process anyway, for technical reasons (crash isolation, Java, cloud service) |
| **REF** | patterns only |
| **AVOID** | — |

Licences verified from LICENSE files by the licensing survey, 2026-10-20 [P].

## KiCad and its interfaces
| Component | License | Action | Notes |
|---|---|---|---|
| KiCad C++ (PNS router, DRC engine, `trigo`, footprint transforms) | GPLv3+ ([LICENSE.README](https://gitlab.com/kicad/code/kicad/-/blob/master/LICENSE.README)) | IN | Porting or linking is fine; keep KiCad copyright headers |
| IPC `.proto` files | GPL-3.0-or-later headers | IN | We may vendor them and generate bindings in any language. The kipy issue #134 wrinkle doesn't affect us |
| kicad-python (kipy) 0.8.0 | MIT (relicensed 2025-02-02) | DEP | One stray GPL header (issue #134), irrelevant to us |
| SWIG `pcbnew` | GPLv3+ | IN, technically PROC | Licence-compatible; removed in KiCad 11, segfault-prone, so keep it in a helper process ([../kicad/kipy-and-swig-bindings.md](../kicad/kipy-and-swig-bindings.md)) |
| kicad-cli | GPLv3+ | PROC | Outputs (Gerbers, DRC reports, upgraded boards) are not covered by KiCad's GPL ([GPLOutput](https://www.gnu.org/licenses/gpl-faq.html#GPLOutput)) |
| PCBWorld-Engine | GPLv3 | IN | Linkable in-process now; the socket boundary is optional, for crash isolation |
| PCBWorld environment/bench | BSD-3 (+Notice.md) | IN | |
| KiCad libraries (symbols, footprints, 3D) | CC-BY-SA-4.0 WITH KiCad-libraries-exception | data | See [data-rulepacks-weights.md](data-rulepacks-weights.md) |
| KiCad demo projects | CC BY-SA 4.0 | data/fixtures | One-way compatible with GPLv3 ([FSF](https://www.gnu.org/licenses/license-list.html#ccbysa)) |

## Routers, placers, agents, MCP servers
| Component | License | Action | Notes |
|---|---|---|---|
| Freerouting (Java) | GPL-3.0 (no "or later" notice found); npm MCP package GPL-3.0-only | IN / PROC | Vendoring, forking or JVM bridging is allowed; the combination is distributed under GPL-3.0. Pass `-da` (analytics). Provenance is cloudy, so don't upstream Freerouting-derived code into KiCad |
| freerouting-client 2.3.0 | MIT | DEP | |
| fastroute | GPL-3.0-or-later | IN | Rust Freerouting derivative |
| TraceMaker v0.12.1 (`db5950f4`) | GPL-3.0-or-later, plus a GPLv3 §7 permission to link NVIDIA's CUDA runtime | PROC (integration approved 2026-11-25); IN allowed | Run as a separate program, not distributed: [TraceMaker](#tracemaker) |
| EasyEDA local router | GPL-3.0 | IN | Freerouting fork |
| route-rnd | GPL-2+ (bundled libs PD, LGPL-2.1+, BSD-3) | IN | "or later" makes it GPLv3-compatible |
| Horizon EDA (embeds KiCad router 6.0.4), LibrePCB | GPL-3.0 | IN | |
| tangency-labs/pcbcraft | GPL-3.0 | IN | |
| Place By Sch (PCM) | GPL-3.0 | IN | |
| vygr C-PCB family | GPL-2.0 | AVOID (unless "or later" is confirmed) | Stale anyway |
| ReplicateLayout, Place Footprints (Mitja Nemec) | GPL-2.0, "or later" unverified | AVOID until verified | KiCad now has Repeat Layout natively |
| KiCadRoutingTools, kicad-tools, kicad-happy, OrthoRoute, Fanout Tool, HierarchicalPCB, Layout Clone | MIT | IN | |
| SubLayout | BSD-3 | IN | |
| Parts Placer | LGPL-2.1 | IN | |
| tscircuit / capacity-autorouter | MIT | IN | TypeScript: port or subprocess |
| Topola | MIT (crate MIT OR Apache-2.0) | IN | |
| Cypress | Apache-2.0 | IN | Keep NOTICE; Apache-2.0 is compatible with GPLv3 one-way |
| DREAMPlace, SA-PCB, PcbRouter, ALIGN, MAGICAL, OpenROAD | BSD-3 | IN | |
| RL_PCB, HierPlace v1.1.0, morningfire-pcb-automation | MIT | IN | |
| mixelpixx/KiCAD-MCP-Server | MIT (depends on kicad-skip, LGPL) | IN | Freerouting wrapper, transforms, prompts |
| kicad-mcp-pro | MIT | IN | Placement scorer weights, evals, golden corpus |
| ProductOfAmerica/mcp-server-kicad | GPL-3.0-or-later since 2026-10-14; MIT ≤0.20.1 (bump 511a50d, 2026-08-15) | IN (all versions) | Byte-preserving CST `_cst.py` (round-trips 15,711/15,711 files), orientation helpers, October transform fixes (b588906, cf501c7, 2d4a55f, fff4209), `tests/kicad_ref` ports, `pcbnew_judge`. **Avoid the MIT-era `_transform_local_to_board`** (textbook-rotation bug) |
| mixelpixx/Konnect | AGPL-3.0 + CLA + commercial | REF | Its MIT portions (CPL rotation table, scoring weights, calculator formulas, release-gate lattice from PRO; DSN syntax from Topola) can be taken from the originals |
| lamaalrajih/kicad-mcp, Diode `pcb`, KiKit, InteractiveHtmlBom, SKiDL, atopile, WebCola | MIT | IN | |
| salitronic/eda-agent, copperhead, DeepPCB plugin, IntelligentElectron/universal-netlist | Apache-2.0 | IN | DeepPCB routing is a cloud service under its own terms |
| Backplane | MIT (ships a KiCad fork, so those parts are GPL) | IN | |
| Seeed-Studio/kicad-mcp-server | README says MIT; no LICENSE file | REF until a file exists | |
| Zane456/PCB-Agent-Teams | "Noncommercial" | AVOID | |
| diodeinc/dsn | no license shown | AVOID | |
| MCP SDKs (`mcp`, `@modelcontextprotocol/sdk`, pynng MIT; fastmcp Apache-2.0; protobuf BSD-3) | permissive | DEP | |

## File tooling, solvers, geometry, simulation
| Component | License | Action |
|---|---|---|
| kiutils | GPL-3.0 | IN, but stale for KiCad 9/10 formats (last PyPI 2024-02-02) |
| kicad-skip | LGPL-2.1+ | IN |
| OR-Tools, SCIP, pymoo | Apache-2.0 | IN |
| HiGHS, Z3, pyribs, Optuna, BoTorch, PySCIPOpt | MIT | IN |
| SMAC3, pycma | BSD-3 | IN |
| PyTorch, JAX, NetworkX, rustworkx | permissive | DEP |
| DEAP | LGPL-3.0 | IN |
| Gurobi (`gurobipy` 13.0.3) | Proprietary | Optional user-installed backend only; never bundle |
| OptiMathSAT | Research and evaluation only | AVOID |
| Shapely (BSD-3) + GEOS (LGPL-2.1) | – | DEP (ship LGPL notice and source with binaries) |
| rtree / libspatialindex (MIT since 1.8.0), Clipper2 / pyclipr (BSL-1.0), sparrow (MIT) | permissive | IN |
| PythonCDT / CDT, jagua-rs | MPL-2.0 | IN (MPL §3.3 secondary-license combination) |
| Shewchuk Triangle (Python wrapper LGPL-3.0) | Upstream bars commercial distribution without arrangement | AVOID; use PythonCDT |
| CGAL (GPL/LGPL-3.0+), `cgal` Python | GPLv3+ | IN |
| openEMS (GPL-3.0-or-later Python) / CSXCAD (LGPL-3.0) | – | IN |
| gerber2ems | Apache-2.0 | IN |
| scikit-rf | BSD-3 | IN |
| PySpice | GPLv3 | IN |
| Elmer FEM | GPL-2.0-or-later | IN |
| ngspice | Mixed per file | Check per component |
| Adaptagrams | LGPL-2.1+ | IN |
| ELK / elkjs | EPL-2.0 OR GPL-3.0-or-later | IN (take it under GPL) |
| azonenberg/pcb-checklist | BSD-3 | IN (quote with notice) |

## Components used at HEAD (2026-12-03)

Re-checked against the imports and `pyproject.toml` on 2026-12-24.

| Component | How | Where |
|---|---|---|
| OR-Tools (CP-SAT), NumPy, SciPy (incl. its HiGHS `linprog`), Shapely 2 / GEOS | DEP | `haslam/pyproject.toml` |
| numba | DEP, optional extra `fast` | `haslam/pyproject.toml` |
| Optuna | DEP, optional extra `stage` (the power-stage search) | `haslam/pyproject.toml`, `tools/research/power/search.py` |
| kicad-cli; SWIG `pcbnew` | PROC | `haslam/src/haslam/route/drc.py`, `haslam/src/haslam/board/pcbnew_io.py`, `bench/src/haslambench/tools.py` |
| Freerouting: fork magnetic-trowel/freerouting (pin `bench/freerouting.ref`) for haslam's bridge, upstream release for the `freerouting` adapter | PROC, built outside the repository; one unmerged patch in `tools/research/routing/freerouting-patches/` | `haslam/src/haslam/route/freerouting.py`, `tools/research/routing/install_freerouting_fork.sh` |
| TraceMaker | PROC, opt-in | [TraceMaker](#tracemaker) |
| ngspice | PROC | `haslam/src/haslam/sim/ngspice.py` |
| FastHenry | PROC, reference oracle in research scripts only | `tools/research/physics/ref_fasthenry.py` |
| PCBWorld evaluation chain, PCBWorld-Engine (KiCad 9.0.8) | PROC, report-only scoring | `tools/research/pcbworld/` |
| pyclipper, rtree | research micro-benchmarks only | `tools/research/solver-bench/geom_bench.py` |
| PyAMG | research solver studies only | `tools/research/physics/hl_node_solver/` |

Every other row of this matrix (kipy, PNS bindings, KRT, Cypress, DREAMPlace, HiGHS/SCIP as direct dependencies, MonoSAT, pyribs, PyTorch/JAX, NetworkX/rustworkx, PythonCDT, jagua-rs/sparrow, openEMS, Elmer, PySpice, scikit-rf, MCP SDKs): not used by any code in the repository.

## TraceMaker

Read from its source tree at v0.12.1 = `db5950f4b8710d322ecaea3599077688a158ebfb` (2026-10-29), on 2026-11-21 [P]:

1. `LICENSE` is the GPL v3 text. `NOTICE` says "either version 3 of the License, or (at your option) any later version" and `SPDX-License-Identifier: GPL-3.0-or-later`. All 193 files under `src/` carry that SPDX header. README and CONTRIBUTING (inbound = outbound) say the same.
2. `NOTICE` adds a GPLv3 §7 permission to combine it with NVIDIA's CUDA runtime. Our build is CPU-only (`TM_ENABLE_CUDA=OFF`). Under §7, whoever conveys a copy may remove additional permissions from it.
3. The licence arrived in commit `89ff58ca` (2026-10-05), three days after the first commit (2026-10-02). The commits before it carry no licence grant.
4. Linked dependencies (NOTICE): Boost, CLI11, Clipper2, Eigen (MPL-2.0), nlohmann/json, SQLite, zstd. All are on the allowed list ([LICENSING.md](../../../LICENSING.md#rules-for-dependencies-and-reused-material)).

How we use it (PROC):
- `tools/research/routing/tracemaker/install_tracemaker.sh` builds it from upstream, outside the repository.
- `haslam.route.tracemaker` (bridge option `first_router`, default off) runs it as a separate program. They exchange files with it: `.kicad_pcb` in, `.kicad_pcb` and JSON out.
- `patches/thread-cpu-clock.patch` (the CPU clock, `tm_clock=cpu`) changes its source: it carries TraceMaker's copyright line beside ours and stays GPL-3.0-or-later.
- We distribute neither its source nor a binary. Its routed boards are benchmark outputs of third-party boards and are never committed.

If we port its pin-first (crowded-source) strict search:

| Target | What the licence texts give | Notices |
|---|---|---|
| haslam (GPL-3.0-or-later) | Both are GPL-3.0-or-later, so the result can stay GPL-3.0-or-later | Keep "Copyright (C) 2026 The TraceMaker authors" and its SPDX line on ported files; mark them modified, with a date (GPLv3 §5a) |
| Freerouting fork (GPL-3.0, no "or later" found) | TraceMaker's code may be used under version 3, one of the versions it offers. The fork as a whole is then conveyed under GPL-3.0 only, as it already is | The same; a ported file may keep its own "or later" header |

Decision (user, 2026-11-25): the integration is approved, since both projects are GPL-3.0-or-later; the notice rules above apply to anything ported.

Still open (these are not legal conclusions):
- Is a port from its documents (`docs/`, `report/`) rather than its code a derivative work? The licence text does not say. Treat it as derived and keep the notices.
- Does haslam calling it through files make one combined program? GPLv3 §5 covers "aggregates", and the FSF FAQ gives an opinion on separate programs. This matters only if we distribute both together, and both are GPL-3.0-or-later anyway.
- If we ever ship the built binary, §6 (the source offer) and the dependencies' notices apply. Its `libstdc++` is linked statically, under the GCC Runtime Library Exception.
- Licence drift: its requirements doc (N8, decision D019) once called the licence "the user's choice". Port only code from commit `89ff58ca` or later, and re-check `LICENSE` and `NOTICE` at the commit actually ported.

## Reuse rules

- Carry notices: keep upstream copyright headers when porting KiCad or Freerouting code, mark modified files, generate `THIRD_PARTY_NOTICES.md` ([compliance-checklist](compliance-checklist.md#notices-and-releases)) [I].
- Re-verify licences each release. Drift examples: kipy GPL→MIT, libspatialindex LGPL→MIT, POA MIT→GPL, Topola's crate vs repo [P].

## Open questions
- Freerouting's Java codebase has no "or later" notice; only GPL-3.0 text and an npm `GPL-3.0-only`.
- ReplicateLayout and PlaceFootprints: is it GPL-2.0-only or "or later"? Unverified.
- The ngspice per-component license map was not built.
- Is the Konnect fixture (Antmicro Kria K26) Apache-2.0? Quoted from a commit message only.

## Sources
- research notes:
  - [licensing.md § 1, § 2, § 6](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/licensing.md) (written for an Apache/MPL core; re-assessed here for GPL)
  - [kicad_mcp_codebases.md § 5](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/kicad_mcp_codebases.md)
  - [existing_tools_and_apis.md § 4 Inferences, § 7](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/existing_tools_and_apis.md)
- primary: [GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html), [FSF license list](https://www.gnu.org/licenses/license-list.html), [MPL-2.0](https://www.mozilla.org/en-US/MPL/2.0/)
