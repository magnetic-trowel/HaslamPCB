<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Run a design end to end and choose a layout: instructions for LLM agents

Scope: the one-command run, and reading, comparing, auditing and selecting finished layouts. Not here: the stages themselves -> [design-a-board](design-a-board.md#stages); switching converters -> [power-converters](power-converters.md).
Keys: pipeline.py run, layouts, select-layout, layout audit, specialist comparison

## Run a design end to end

Once the design directory contains the circuit and its board definition,
use the same command for ordinary boards and boards with switching converters.

```sh
pipeline=tools/research/llm-design/synth/scripts/pipeline.py
python "$pipeline" path/to/design run
python "$pipeline" path/to/design status
```

`run` resumes at the first unmet gate, including optional converter synthesis.
It builds the schematic, checks the starting board, searches outlines, routes
seeds and evaluates the passing layouts. On success it prints the selected
KiCad board and evidence directory. Use that path to open the routed PCB.
The board in the design's `out/` directory is the starting board. Both
`status` and successful `physics` selections print the current routed path
while its gates still pass. Inspect `eval/modules.json` for actual
specialist use and `eval/status.json` for the electrical verdict.

For an LLM, `python "$pipeline" path/to/design layouts` returns JSON with the
current selection and passing alternatives. It checks the archived files
without running another search. Use `board_content.groups` to spot seeds
that produced the same board after ignoring UUID fields and top-level item
order. Compare one representative per group first. Every ID retains its own
evidence and can still be selected. Grouping does not establish electrical
equivalence. The host cost uses the design's pricing
model. Specialist frontier flags compare layouts within each search group.
Mesh ranges show observed variation across sampled meshes. They do not
bound physical error. Follow the receipt path for model assumptions and
load profiles. Each layout's `fallback_passives` lists modeled capacitors
and inductors whose nominal values had to be assumed. An empty list still
allows estimated parasitics. Inspect `base_passives` in the evidence folder's
`excite.json` for nominal values, bias corrections and winding resistance
before edits or corner sweeps. Changes to matched passive catalog records
invalidate cached evaluations. A stale archive returns a nonzero exit code.

Choosing a layout with `--select-layout` reruns the layout audit on that
board before refreshing physics. If the audit fails, the previous selection
stays in place. Run `python "$pipeline" path/to/design layouts --audit` to check every
passing board again without changing the selection. It refills zones and
runs KiCad DRC on temporary copies, checks the schematic, nets and ordered
parts, and replays the mechanical and specialist checks. It also reruns the
electrical width check using the current solver and the design's intent
and current injections. Each layout's `audit.width` lists failed nets,
warnings and unresolved inputs. Any failed check gives a nonzero exit code.
This requires the original module offers and KiCad environment. The audit
does not repeat the complete converter simulation or approve fabrication.

The pipeline's `status.json` also records finished layouts under `physics.choices`
and verdicts under `physics.seeds`. To choose another passing layout, use
`python "$pipeline" path/to/design physics --select-layout s2` with its ID.
HaslamPCB checks the archived inputs and reruns physics for that layout.
Pre-finish module options still need host validation before selection.

For a converter, inspect `physics.seeds.<id>.specialist` before recommending a
layout. It reports the local frontier, mesh sensitivity, assumptions and any
battery energy profiles with their model boundaries. The host score ranks
the whole board and can favor a different layout from the specialist's
preference. When `unstable` is true, check `holdout_escapes` and `phase_escapes`
before claiming an improvement. The full evidence is in the corresponding
`physics.evolution` receipt. Changing a receipt invalidates the physics gate.

In `layouts`, the specialist's `frontier` flag applies within its seed.
`specialist_comparison` compares finished boards across seeds with matching
model inputs, operating evidence, loops, grid policy and physical axes.
`objective_bounds` are empirical refinement intervals, not guaranteed error
bounds. A layout dominates another only when its upper endpoint is no worse
than the other's lower endpoint on every axis and strictly better on at
least one. Check `unresolved` pairs and `unranked` layouts before deciding.
Older receipts, missing confirmation meshes and sensitivity failures can
leave layouts unranked. This comparison leaves every passing choice available
and does not change the host's selection.

If a gate fails, inspect its log, address the cause and repeat the command.
A size search can need several batches. Use `--attempts N` to change the batch
size. Use `run --through preflight` for an early check or `run --through fab`
to continue through warning acknowledgments, independent review and fabrication
checks. The runner never supplies its own approvals.
