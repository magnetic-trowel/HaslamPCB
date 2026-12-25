# Measured comparisons of existing routers, agents and AI tools (and the datasets behind them)

Scope: published numbers comparing routers, LLM agents and AI layout tools; benchmark datasets. Not here: PCBWorld stack, reward and per-metric tables -> [../routing/pcbworld.md](../routing/pcbworld.md); Freerouting internals and nightly tiers -> [../routing/freerouting.md](../routing/freerouting.md); our evaluation stack -> `verification/`.
Keys: PCBWorld-Bench, D3-A, D3-B, D3-C, clean pass, CP@5, @1, routability, engine engagement, Freerouting 2.1.0, 2.5.0, PCBench, EEBench, EDA-bench, PCBGolf, tscircuit datasets, Z01, SRJ33, TraceMaker, fastroute, devbisme, placement benchmark, 0 DRC, RealPCB, Esuna Labs, PrimePCB, PCB Gym, DeepPCB benchmark, Arcanum Labs, Koppar, zap25, Trouting, place-and-route benchmark, outside benchmark

## Headline facts
1. PCBWorld-Bench is the only academic multi-tool routing benchmark with a public chain [P]; no longer the only comparison (2026-11-20): two open harnesses publish per-board data, both vendor-run (Koppar [autorouter-bench](https://github.com/Koppar-AI/autorouter-bench), Zap! [compare](https://zap.mutual.solutions/compare)) [V], and an academic D3-C table exists ([arXiv 2611.08175](https://arxiv.org/html/2611.08175v2)) [P].
2. Since December 2026 four benchmarks grade placement and routing together, all for agents ([table](#place-and-route-benchmarks-with-outside-graders)); none ranks classical placers. No independent benchmark of Quilter, the DeepPCB router or Flux; vendor numbers are not comparable [P].
3. "0 DRC" is a weak metric: a no-tools Claude Code board passed DRC while routing signals through the GND plane (devbisme test); 44.1 % of the DRC-clean boards of PrimePCB fail its physical rules, and 97 % of the layouts of the DeepPCB benchmark are connected and clean but 31 % meet every criterion [P].
4. PCBWorld's Freerouting baseline (2.1.0) is stale (2.5.0 and 2.6.0 numbers below) [P].

## PCBWorld / PCBWorld-Bench
Paper, datasets, CP@5 definition (best-Φ rollout of 5, not "any of 5 clean"), @5 and @1 tables for Freerouting 2.1.0, KRT, PPO, GPT-5.4, OrthoRoute, engine engagement and times → [../routing/pcbworld.md](../routing/pcbworld.md#results-table-21-5). DeepPCB's own @1 claim → [deeppcb.md](deeppcb.md#vendor-reported-numbers) [V].

## Other router and tool measurements
| Item | Numbers | Tag |
|---|---|---|
| Freerouting self-reported suites | v2.5.0 release notes: 30.9% → 75.0% clean on 1,157 boards; nightly (1,142 fixtures without zones): 2.6.0-RC3 87.7%, RC4 92.4% on tiers A+B only; with zones restored 2.5.0 63.5%, RC16 58.8% ([PR 1184](https://github.com/freerouting/freerouting/pull/1184)), 2.6.0 final 90.0% ([release](https://github.com/freerouting/freerouting/releases/tag/v2.6.0)); "clean" = Freerouting's own check → [../routing/freerouting.md](../routing/freerouting.md#nightly-benchmark) | [P] self-reported |
| fastroute vs Freerouting (20 boards) | 510 s (420 s with PGO) vs 2,102 s; 20–300 MB vs 1–2 GB | [P] self-reported |
| Trouting 0.5.x (MIT) | D3-A / B / C 1.00 / 1.00 / 1.00; 34 of 37 PCBench boards with ≥4 layers clean (KRT 0.24 8, human copper 36). haslam: D3-A/B 1.00 / 1.00, D3-C 0.90 (haslambench's scorer, one attempt, 2026-11-21) → [pcbworld](../routing/pcbworld.md#datasets) | [P] author-run, PCBWorld's scorer |
| Koppar router, Dec 2026 | own harness ([autorouter-bench](https://github.com/Koppar-AI/autorouter-bench), MIT): 17 of 25 "zap25" boards connected, 12 clean; 8 of 8 on its own set | [V] |
| kicad-tools TraceMaker | ≈0.99 / 1.00 / 0.90 vs Freerouting 2.2.4 ≈0.7 / 0.7 / 0.2 (single 60 s runs) | [P] self-reported (corrected baseline, VK) |
| KRT | 47/47 FTDI nets in 8.6 s; 28/28 LVDS pairs in 29.7 s; ongoing A/B on open-source boards | [P] self-reported |
| devbisme dual-ADC test | 8 AI tools + null baseline; all routed boards used Freerouting; null baseline $11.16 "DRC clean" with signals on the GND plane. Table → [kicad-ai-tools-and-mcp-servers.md](kicad-ai-tools-and-mcp-servers.md) | [P], unvalidated |
| POA A/B | Plain Claude Code 18/18 single edits vs 3/18 with an MCP-only plugin; 1.8× context → [../kicad/mcp-server-lessons.md](../kicad/mcp-server-lessons.md) | [P], small |
| DeepPCB | KiCad page 27,721 boards, 95.6% ≥95%, median 96.9%; platform mean 96.1% but only 87% ≥95% (the two vendor sources disagree) → [deeppcb.md](deeppcb.md#vendor-reported-numbers) | [V] |
| Quilter Speedrun | 38.5 h vs 428 h quoted; SOM placement human → [quilter.md](quilter.md#project-speedrun-dec-2025) | [V] |
| Cadence, Zuken | ">10X"; 25 vs 70 min placement (EMA); 45 min → 30 s (Zuken) → [commercial-incumbents-and-startups.md](commercial-incumbents-and-startups.md#incumbent-eda-vendors) | [V] |
| EEVblog 2010 | Freerouting 11 vias vs 18 manual on one board | [S] |

## Place-and-route benchmarks with outside graders
Pages opened 2026-12-24. haslam has no official score on any of them. Their boards are test boards: never fit, tune or mine them.

| Benchmark | Task and grader | Published results | Licence, caveats |
|---|---|---|---|
| **RealPCB** (Esuna Labs; [site](https://www.esunalabs.com/realpcb/), [repo](https://github.com/esunalabs/realpcb)) | 53 private and 20 public production boards: outline, locked mechanical parts, circuit and rules given; place and route in KiCad 10, no autorouter installed. Pass = all connected, no new copper faults, pours only on the nets the brief names, and geometric proxies of physics (decoupling and regulator loops, ground under signals, supply squares, pair match) within 1.5× of the engineer's | Private set, one run per board: GPT-6.3 Astra 73.6 % ± 11.9, GPT-6.2 Astra 69.8 %, GPT-6.2 Sol 66.0 %, Fable 5.2 60.4 % (site; the repo's README lists no GPT-6.3) | Grader Apache-2.0; one party reports; margins are its choice; public layouts are on the internet |
| **PrimePCB** ([2612.31262](https://arxiv.org/abs/2612.31262), 2026-12-18; [repo](https://github.com/evolvent-ai/PrimePCB)) | 50 two-layer boards of 11–89 parts, movable parts scrambled, mechanics fixed. Pass = KiCad DRC, SPICE with parasitics extracted from the copper, 3-D fit and craft rules | 16 agents: 17.2 % of trials pass; best GPT-6.2 Astra 52.0 % at one try, 76.0 % within three; agents claimed success on 74.7 % of failed attempts | Repo Apache-2.0, paper CC BY-NC-SA; small boards; rules written by agents |
| **DeepPCB benchmark** (Arcanum Labs, [2612.22897](https://arxiv.org/abs/2612.22897), 2026-12-14; not the DeepPCB router) | 14 subcircuits of 2–20 parts, 107 engineering criteria, graded by an LLM with measuring tools | 672 layouts: 97 % connected and DRC-clean, 31 % meet all criteria, best model 44 % | Software Apache-2.0, task text not covered; tiny circuits; several source designs are in public corpora |
| **PCB Gym** ([NeurIPS 2026 workshop](https://neurips.cc/virtual/2026/161602)) | Joint placement and routing, 2–12 layers | 32.1 % DRC-valid and fully routed | Abstract page only read [S] |

## Agent-level benchmarks and datasets
| Benchmark | Facts |
|---|---|
| **EEBench** (atopile) | Agents submit atopile bundles; deterministic build, SPICE at worst-case corners, BOM checks; score = 0.65 × technical + 0.35 × cost efficiency. "**Layout is deliberately out of scope** — sequenced, not forgotten"; V2 adds layout and fabrication. Tasks private. Snapshot Sept 2026: Claude Opus 5.5 75.0%, GPT-6 Astra 69.3% [P/S] ([methodology](https://eebench.org/methodology.html)) |
| **EDA-bench** | 35 Harbor tasks; agent reconstructs a full KiCad project, checked on schematic, PCB, connectivity, physical realization, ERC/DRC, functional contract. ICML 2026 "EDA Bench: Functional Failure Modes in PCB-Generating Agents" [S]; no model results in README [P] |
| **comma.ai PCBGolf** | score = PCBA bounding-box volume (mm³) + 50 × vias + 5,000 × copper layers; JLCPCB-manufacturable; $1,000 prize; deadline 2026-10-12 (past). **No licence file** → fetch-only [P] |
| **tscircuit** | `autorouting-dataset-01` (200 problems); `tscircuit/autorouting` (archived); `dataset-zero-obstacle-high-density-z01`; **Z01**: 1M 2-layer input/output images for vision models from `@tscircuit/high-density-a01` on random 10×10 mm problems (Hugging Face, 2026-02-26); SRJ33 (37 DRC-failure inputs) + Autorouter Benchmark Dashboard; `dsn-converter` [P] |
| **PCBench** | MIT, 21★. README "164 printed circuit boards", but `master_metadata.json` lists **1,194 designs from 846 repos** (2023-08). Ships `raw.kicad_pcb`, `processed.kicad_pcb`, PCB-RDL `final.json`, augmentation, RL environment. PCBWorld derives 679; Freerouting cites 1,157. Per-board licences mixed (54% none) → [../licensing/data-rulepacks-weights.md](../licensing/data-rulepacks-weights.md) [P] |

## Benchmark plan for our system
Tracks and corpus recipe → [../verification/benchmark-plan.md](../verification/benchmark-plan.md). Additions from the tool survey [I]:
- Secondary routing sets: Freerouting's PCBench suite and scores, tscircuit sets. Re-run current baselines (Freerouting 2.6.0, fastroute, kicad-tools, tscircuit router) on D3-A/B: comparing with the paper's 2.1.0 overstates gains.
- Report length vs lower bounds (`V2_LOWER_BOUND`) and layout-quality checks DRC misses, next to clean pass, routability, DRV, vias, wall time.
- Placement benchmark: strip placement from D3 boards, score downstream clean pass, wirelength, vias, rule proxies (decap distance); add multilayer boards; publish failures with PRO-style attempt accounting ([../kicad/mcp-server-testing-practices.md](../kicad/mcp-server-testing-practices.md)).
- Showcases (fetch-only): PCBGolf, devbisme dual-ADC test. Optional external baselines, never dependencies: DeepPCB (API), Quilter (manual upload), Electra (licence).

## Open questions
- PCBench counts (164 / 679 / 1,142 / 1,157 / 1,194) only partly reconciled; 1,194 vs 1,157 is perhaps loadable or convertible boards [I]. Release-note (1,157) and nightly (1,142) suites differ; tier definitions may too.
- PCBWorld did not evaluate Freerouting 2.5, fastroute, kicad-tools, tscircuit, Quilter or Flux; DeepPCB's leaderboard claim is self-reported.
- No independent SI measurement of AI-routed boards exists.

## Sources
- research notes: [existing_tools_and_apis.md § 5](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/existing_tools_and_apis.md); [verification_kicad_and_tools.md § 1 (#19–20, #26, #46), § 5 (9–10)](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/verification_kicad_and_tools.md); [patents_and_industry.md § 2, § 4, § 6](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/patents_and_industry.md); [licensing.md § 1G](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/licensing.md)
- primary: [PCBench](https://github.com/PCBench/PCBench), [Freerouting scoring.md](https://github.com/freerouting/freerouting/blob/master/docs/scoring.md)
