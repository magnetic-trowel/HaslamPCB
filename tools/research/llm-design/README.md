<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# llm-design

For a buck converter, add the electrical envelope (`d.converter(..., electrical=...)`) when the datasheet or design data for its fields is known: source and load pins, source impedance, effective capacitance per case, and limits that are design requirements, each with its evidence. Never invent a value to fill a field; leave the envelope out instead. Grids, harmonics, pad current shares and the choice among alternatives are the engine's. Fields: the [stage integration guide](../../../docs/topics/architecture/stage-integration.md).

Designs from plain-language briefs, and the tools that take them to boards.

- The process, step by step, with its gates and known gaps (start here):
  [docs/topics/workflow/brief-to-board.md](../../../docs/topics/workflow/brief-to-board.md).
- `synth/`: haslamsynth, typed circuit IR -> checked KiCad schematic and `<slug>.haslam_intent.json`
  ([synth/README.md](synth/README.md)); `synth/scripts/sch_to_board.py` builds the unplaced board.
- `designs/<slug>/`: one design each ([designs/README.md](designs/README.md)); `solar-small/` also holds
  the layout A/B and scoring scripts (`run_ab.sh`, `eval_ab.sh`).
