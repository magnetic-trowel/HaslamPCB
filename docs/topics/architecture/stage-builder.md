<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage builder: proposal interleaving and shared-bank loop patterns

Scope: `haslam.stage.builder` (proposal stream merge, edit records, shared-bank loop patterns) and the
circulating-mode sweep points of `haslam.stage.impedance_search`. Not here: the beam search that consumes the
proposal streams -> [stage exploration](stage-exploration.md); broadband reduced models and hosted comparison ->
[stage broadband](stage-broadband.md); per-bank loop matrices -> [stage loop pose](stage-loop-pose.md).
Keys: haslam.stage.builder, interleave, record_edits, shared_paths, haslam.stage.impedance_search, with_modes,
circulating modes, test_stage_builder.py

## Callers

| function | caller in tree |
|---|---|
| `interleave(streams)` | `stage_feedback.refine` proposals (`stage_corridor.Experiments` poses, neck planner, `options_for`) |
| `record_edits(edits)` | `stage_feedback.refine`: converts dataclass proposals to dicts before `trajectory.json` |
| `shared_paths(banks)` | `broadband._sampler` (the reduced model's multiport extraction) |
| `impedance_search.with_modes(hz, series)` | `broadband.impedance_peaks` |

## Proposal interleaving

`interleave(streams)` yields round-robin from each zero-argument generator factory. A stream raising
`ValueError`, `ArithmeticError`, `RuntimeError`, `OSError` or `LookupError` yields one
`("planning", (), 1., {"failure": "<Type>: <msg>"})` move and ends; other streams continue.

## Shared-bank loop patterns

`shared_paths(banks)`: banks must share names and parts; incidence rank must equal `len(names) + len(banks) − 1`
(separable sources, no repeated sink). Patterns use abstract graph keys `("bank", name)`, `("load", i)`,
`("return", i)`, `("cap", name)`, never pad labels. Returns `(drives, patterns)`.

## Circulating-mode sweep points (impedance_search)

`series` = `[(R_src, L_src, None), (ESR_i, ESL_i, C_i), ...]`, source first, capacitors in bank order.
`with_modes(hz, series)` returns the sweep ∪ the lossless circulating-mode frequencies `√eig(K, L)/2π` inside it,
`K = diag(1/C_i)`, `L = diag(ESL_i) + L_src` (the eliminated source current makes the source inductance common to
all modes; diagonal external L only). These samples expose narrow peaks; loss shifts the true extrema, which the
caller refines.

Removed from the production path (code at tag `archive/stage-builder-research-j101`): the per-case bank comparison
(`band_peak`, `operating_case`, `evaluate_bank`, `comparison`, `electrical_guard`), `shared_field`, `phase_envelope`,
`host_replay` and the minimax menu search (`impedance_search.tones`, `challenge`) ->
[stage builder research modules](../../research/stage-builder-research-modules.md).
