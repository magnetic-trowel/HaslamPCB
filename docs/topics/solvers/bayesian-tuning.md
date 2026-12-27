# Bayesian optimization and LLM-guided tuning of placer/router knobs

Scope: BO and LLM-guided BO for placer/router parameters. Not here: evaluation fidelity ladder -> [multi-fidelity](performance-and-multifidelity.md#multi-fidelity-evaluation-ladder).
Keys: Bayesian optimization, BO, MOBO, MOTPE, TPE, Optuna, Rustuna, AutoSampler, OptunaHub, LLAMBO, AutoDMP, BoTorch, SMAC, BOHB, hpbandster, ChatEDA, PCBAgent, Pareto front

## Tools and evidence

| Tool | Facts |
|---|---|
| Cypress tuning | MOTPE in parallel across GPUs over 8 parameters (initial position, density weight, target density, net-crossing weight, LSE γ, learning rate, optimizer); objectives Freerouting routability + track length ([slides](https://ispd.cc/ispd2026/slides/2025/protected/3_1_slides.pdf) [P]); repo also ships BOHB via hpbandster; ranges → [analytical](analytical-differentiable.md#cypress). Multi-objective BO of placer knobs is proven for PCBs |
| AutoDMP (NVlabs) | DREAMPlace + ABCDPlace with multi-objective hyperparameter BO (VLSI); example 20 iterations × 2 workers ([README](https://raw.githubusercontent.com/NVlabs/AutoDMP/main/README.md) [P]) |
| Optuna 5.0.0 (MIT) | TPE/MOTPE, NSGA-II, CMA-ES, GP, AutoSampler "Full Support for Multi-Objective & Constrained Optimization"; Rustuna experimental TPE/MOTPE/NSGA-II/CMA-ES, several to several-hundred× faster for cheap objectives ([PyPI](https://pypi.org/pypi/optuna/json) [P]) |
| **LLAMBO** (Liu, Astorga, Seedat, van der Schaar; ICLR'24; [arXiv 2402.03921](https://arxiv.org/abs/2402.03921) [P]) | BO in natural language: zero-shot warm-start, LLM as discriminative/generative surrogate, candidate sampling; 74 Bayesmark/HPOBench tasks (GPT-3.5); authors: much larger compute footprint, low-dimensional HPT focus, use early or as one component |
| OptunaHub LLAMBO sampler ([hub](https://hub.optuna.org/samplers/llambo/) [P]) | Drop-in LLM-guided BO; `custom_task_description` beyond tabular ML; categorical params → random search; prompts forbid re-proposing observed points; GPT-4o-mini $0.05–0.10 per 30-trial run |
| LLAMBO reproducibility ([arXiv 2511.18891](https://arxiv.org/abs/2511.18891) [P]) | Llama 3.1 70B broadly confirms warm-start gains and sampler beating TPE/random; Gemma 27B, Llama 3.1 8B "unstable or invalid predictions" |
| BoTorch 0.18.1 (MIT), SMAC 2.4.1 (BSD-3, multi-objective + multi-fidelity facades) | [PyPI](https://pypi.org/pypi/smac/json) [P] |
| ChatEDA | LLM agent orchestrating RTL→GDSII tool flows ([arXiv 2308.10204](https://arxiv.org/abs/2308.10204) [P]) |
| PCBAgent | LLM reweights RL score terms from user language (+39.6% NSLW) → [LLM-guided](../placement/llm-guided-placement.md) |

LLAMBO's benefit lies in the sparse early phase on low-dimensional spaces; small open backbones are unstable.

## Tuning recipe

[I]
1. LLM writes the Optuna search space and constraints from design intent; keep it small (~5–15 continuous knobs).
2. LLAMBO or the LLM's own zero-shot proposals for the first ~10 trials (strong backbone if the LLM acts as surrogate).
3. MOTPE/NSGA-II for the bulk (Rustuna if objectives are cheap).
4. Multi-fidelity pruning HPWL → RUDY → quick route → Freerouting → [multi-fidelity](performance-and-multifidelity.md).
5. LLM chooses from the Pareto front and explains the trade-off.
- Tune both placer weights and router negotiation schedules ([PathFinder](../routing/pathfinder-negotiated-congestion.md)).

Own evidence on the lever's size [C] (no BO run on the placer or router was made): the best arm per board, picked on one seed and scored on another, is worth −2.1 % opens [−5.1, +0.7], one global arm −2.5 % [−5.8, +0.6] ([dead ends § 6](../../research/dead-ends-2611.md#6-llm-diagnosis-from-report-test-on-past-abs)); no static Freerouting cost factor moved opens by more than 2.4 % ([settings](../../research/routing/freerouting-settings-2611.md)). Per-board tuning of today's knobs would mostly fit seed noise [I]. Optuna is used only in the power-stage search ([stack](recommended-stack.md#integrated-at-head)).

## Open questions

- No published study applies LLAMBO or other LLM-BO to EDA/PCB parameters; original LLAMBO repo URL unverified (aggregator lists `tennisonliu/LLAMBO`, MIT).

## Sources

- [solver_toolbox.md § 4](../../../research_notes/LLM%20driven%20PCB%20placement%20and%20routing/solver_toolbox.md)
