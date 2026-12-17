<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Stage build: one synthesis, a module for the bridge and a spec for elastic

Scope: `haslam.stage.build`, the one place a run gets its converter stages from: the synthesis subprocess, its
budget and cache, the `StageSet` it returns, and the two writers that turn a stage variant into what each flow
holds. Not here: how elastic places and picks the variants -> [stage integration](stage-integration.md); the
synthesis search itself -> [stage exploration](stage-exploration.md); proposal interleaving (`haslam.stage.builder`,
a different module) -> [stage builder](stage-builder.md).
Keys: haslam.stage.build, StageSet, Stage, Variant, build, from_menu, to_elastic, to_module, write_modules, vector,
need_s, cache_key, stage_modules=auto, STAGE_DEFAULTS, HASLAM_STAGE_SRC, HASLAM_STAGE_CACHE, HASLAM_STAGE_SYNTH_S,
test_stage_build.py

## One set, two formats

```text
board --build()--> StageSet --to_elastic()--> elastic stage spec (haslam.module/1 + haslam.elastic.stage/1)
       from_menu()-'        '--to_module()---> role-based haslam.module/1 (haslam.joint holds it)
```

| caller | how it fills the set | what it writes |
|---|---|---|
| `haslam.elastic --stages auto` (`elastic.stages.synthesize`) | `build` | `to_elastic` per stage; `stages.pick` probes the variants in the board |
| `haslam.joint.cli run` (default `stage_modules=auto`) | `stage.menu.build`, then `from_menu` | `write_modules` into `<work>/stage_set`, then the run holds that folder |

`haslam.joint.cli` holds the board's stages by default (`joint.stages.STAGE_DEFAULTS`: `stage_modules=auto` with
`stage_soft_price`, `stage_feed_copper`, `stage_soft_out` and `stage_pick_axes=W,displaced`; `--set stage_modules=0`
runs without stages). j101-staged-builder compared, on 43 boards x 3 seeds paired, the staged pipeline without stages
(a), with the stage search's modules (b) and with `build`'s synthesis as the set's source (c):

| pair | clean runs | physics_total GM ratio | CPU GM ratio | Pareto |
|---|---|---|---|---|
| b vs a | 127 / 125 | 0.898 [0.843, 0.951] | 3.45 | b dominates |
| c vs b | 117 / 127 | 1.078 [1.013, 1.143] | 1.17 | b dominates |

So the run fills its set from the search alone. The synthesis keeps serving `haslam.elastic`; on haslam.joint it
dropped whole stages where every layout it made failed one of its hard screens (the DC screen's 10 K rise, a port
left unconnected after its lanes were reserved), which the search's menu did not.

What the default holds was then measured on the 27 of those boards whose stage menu has modules (the others hold
nothing, so nothing changes), 3 seeds paired (j101-stage-held): the default run (g: no `--set`) against the
staged pipeline without stages (a) and with the stages by `--set` before the hold's fixes (b):

| pair | clean runs | unconnected | physics_total GM ratio | CPU GM ratio | Pareto |
|---|---|---|---|---|---|
| g vs a | 80 / 77 | 1 / 2 | 0.826 [0.745, 0.923] | 9.2 | g dominates |
| g vs b | 80 / 79 | 1 / 2 | 0.982 [0.908, 1.064] | 1.7 | g dominates |

59 of g's 81 runs deliver a held stage; the others deliver the default flow's board (16 held one but routed it less
clean, 6 held none). The fixes behind the hold, each found on a board that dropped its stage: the hold is judged
with the board's own project rules (the board's edge clearance, not the loader's default); a back-side stage's module
is written front side up (its copper had been held on the far side from its parts: jrsteensen absis, feastorg
slice, id-studiolab radar, physics about 0.5 to 0.8 of b's once held); a held part's pads are checked against its
neighbours' pads (a part with no courtyard was held on a neighbour's pad); and `module._exits` cuts a lane, with the
net's track held along it, for every held pad the held copper would cut off from its net (a controller's FB or SS
pin, a bootstrap net joined through the held copper, a pour another net's pour boxes in), each lane keeping its
clearance from the lanes laid before it and a net those lanes strand laid first.

## build

`build(board, cells=None, trials, variants, jobs, seed, deadline_s, feedback_steps, portfolio, ...)` runs
`tools/research/elastic/stage_synth.py` in a subprocess, one stage per supported commutation cell, and returns
`(StageSet, report)`. A board without a commutation cell starts nothing (`report.skipped`). The output is cached
under `HASLAM_STAGE_CACHE` (default `/var/tmp/$USER/elastic/stages`); `cache_key` hashes the board files, the git head,
the haslam sources, the synthesis helpers, `tools/research/power`, the environment it reads (`SYNTH_ENV`) and the
arguments. `need_s(board)` is the synthesis's own work budget (counted on `haslam.budget`'s clock, sized by the
board's cells; `HASLAM_STAGE_SYNTH_S` overrides); both flows start the run clock after it. The synthesis splits
`deadline_s` over its groups of cells: each group gets its cells' share plus what earlier groups left unused, so a
group that runs over never takes a later group's share.

## StageSet

| class | fields |
|---|---|
| `StageSet` | `board`, `stages`, `failed` (cells the synthesis could not build, with reasons), `facts` (`work/operating.json`), `report`, `file` |
| `Stage` | `name`, `anchor`, `cells`, `members`, `variants`, `record` (the synthesis's module, raw) |
| `Variant` | `board` (its stage board), `spec` (the variant merged onto the module), `vector`, `record` (the raw entry) |

Variant 0 is the module without its alternatives; each alternative is either a whole portfolio record or a
partial record merged onto the module. Every variant names its stage board (`source.stage_board`).

`vector(spec)` holds only the measurements the variant carries, never a filler:

| key | value |
|---|---|
| `W.stage` | sum of the cells' `quote_W`, when every cell has one |
| `exceed.thermal_K` | `max(0, excess_K)` of the estimated thermal state |
| `u.dc` | max over the nominal `dc_screen` rows of `max(rise_K / DT_MAX_K, max_via_util)` |

## Writers

- `to_elastic(stage)` reassembles the synthesis's records: `stage_set` then `to_elastic` round-trips the file
  exactly.
- `to_module(stage, k, source_board, facts)` writes variant k as the role-based `haslam.module/1` that
  `haslam.module.plan` matches: slots (role, footprint, anchor-frame pose) from the variant's stage board, the
  anchor and roles from `spec.roles`, copper from `zone_objects` or `copper`, vias, lane tracks and vias, ports,
  `source` (cells, stage board, variant, builder), `objectives ["watts"]` with `values [W.stage]`, `judged`
  (`stage_W`, the vector, `limit_u`), the quotes, the facts, and the feeds (`pad_currents` on the source board).
  A variant that is already role-based (a menu module) passes through unchanged.
- `write_modules(S, folder, source_board)` writes `<stage>.v<k>.module.json` for every variant and returns
  `(files, skipped)`; a variant whose stage board is missing is skipped with the reason, recorded in the run
  report (`stage_menu.not_written`).
