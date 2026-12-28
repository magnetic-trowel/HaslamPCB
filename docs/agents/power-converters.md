<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power converters: instructions for LLM agents

Scope: how the pipeline places and routes switching cells, adding a converter to a design, and the battery buck example. Not here: running a design -> [run-a-design](run-a-design.md); the research behind it -> [converter research](../../tools/research/converter/README.md).
Keys: modules.json, power.json, power_module, switching cell, buck, boost, converter search

## Switching placement on the main path

During sizing and layout, HaslamPCB identifies exposed switching cells in
the schematic and generates fresh module placements and routes from the
host footprints. The current specialist targets movable, front-mounted,
two-layer buck and boost cells. Automatic recognition needs no extra file.
The LLM can optionally put `modules.json` beside `design.py` to declare
ownership and require the specialist. For example, a schematic with U1
and L1 on a buck switching net could use

```json
{
  "schema": "haslam.modules/1",
  "modules": [{
    "topology": "buck",
    "roles": {"controller": "U1", "inductor": "L1", "input_caps": ["C1","C2"]},
    "nets": {"vin":"BAT", "vout":"CORE"}
  }]
}
```

Use actual schematic references and resolved net names. Omit known roles
to let the engine infer them. Other roles include `output_caps`,
`bootstrap_cap`, `switches` and `feedback`. Use a full `cell` ID for a
multi-output controller. An explicit capacitor bank narrows ownership.
Contradictions and ambiguous matches fail. Declared modules default to
`required: true`. Set `automatic: false` at the root to limit discovery to
declared and synthesized modules. The optional root `trials` controls the
number of local layout starts per cell (default eight).

Inspect `eval/modules.json` in each layout run. It records proposals,
rejections, host selection, retained geometry, the M19n operator study
and any ordinary-layout fallback. A required module must survive routing
and verification. Keep operating currents, frequency, ripple and thermal
requirements in the normal design intent. A successful layout audit alone
cannot establish closed-loop stability or qualify a board for fabrication.

## Add a converter to a host design

The optional BOM search currently supports one nonisolated battery buck.
It uses the M18 battery models and reference layouts to select parts. M19m
then generates new placement and routing candidates and M19n evaluates
changes on the routed host. The reference layout never enters the host
menu. Before writing the circuit, copy [power19.json](../../tools/research/converter/power19.json)
to the design directory as `power.json`. Alternatively, put that object
in the `synthesis` field of `modules.json` and omit `power.json`. The example is a small, reproducible search
with one controller. Omit `controller` to let HaslamPCB choose, and omit `layouts`
for the normal 68-layout budget. Supply a supported profile and a noncolliding
`first_ref`. The default `jlc2` matches the host two-layer stack.
Set `HASLAM_CONVERTER_PYTHON` to the research environment's Python if it differs
from the pipeline interpreter. KiCad is found as in the rest of the pipeline (`HASLAM_KICAD_CLI`, else `HASLAM_KICAD_WRAP`).

```bash
python tools/research/llm-design/synth/scripts/pipeline.py designs/my-board power
```

Read the printed recipe's `parts` and `selection` for the BOM, land dimensions,
modeled performance, warnings, assumptions and verification coverage. The LLM
supplies reviewed PartDefs and declares the host rails. In `design.py`, with
`cards` keyed by selected MPN (by value for a programming resistor), use

```python
supply = d.block("supply")
buck = supply.power_module(cards, vin="BAT", vout="CORE", gnd="GND")
```

Continue with `pipeline.py designs/my-board run` to build and evaluate the board. The
pipeline supplies the recipe to the schematic, verifies the unplaced board and
offers fresh module alternatives to the host placer during sizing and layout. Research
footprints are geometry references only. Use verified host footprints with matching
lands. A mismatch stops binding. The host may decline a stage during legalization.
Check the routed result and host physics before relying on the module's estimates.
For alternatives run `choices18g.py` on the `search` directory beside the recipe.

## Run the battery buck example

Activate haslam's environment (`source ~/.cache/haslambench/env.sh && source haslam/.venv/bin/activate`) and use a
new design directory. The run takes two to four hours on eight cores. The first command
selects a converter recipe and generates a two-layer test fixture with a
resistive load. The second uses the same pipeline as other host designs.

```sh
python tools/research/converter/benchmark19b.py --example designs/battery-buck
python tools/research/llm-design/synth/scripts/pipeline.py designs/battery-buck run
```

The example uses research footprints and incomplete part ratings. Use it to
check integration. It requires independent component and mechanical review
before fabrication. To resume, repeat only the second command.

For a **nonisolated 1.8 V battery buck**, translate the prompt into a copy of
[cell18g.json](../../tools/research/converter/cell18g.json). Supply the input range,
ambient temperature, load currents in mA and time fractions summing to one.
Supply the battery resistance in ohms and pairs of cumulative discharged mAh
and open-circuit volts. The example uses a normalized 1 Ah curve and an assumed
0.12 Ω source. Ask for missing critical constraints or declare assumptions.
Confirm the fabricator's minimum track width and clearance before enabling fine pitch.

From the repository root in the [research environment](../../tools/research/converter/README.md)
with KiCad CLI available, run this example in Bash.

```bash
cd tools/research/converter
export PYTHONPATH="$PWD/../buck:$PWD/../../../haslam/src${PYTHONPATH:+:$PYTHONPATH}"
python campaign18h.py cell18g.json run18h 240 5 5924107 0.20
python choices18g.py run18h 1
```

The last four search arguments are placement count, workers, seed and minimum
feature size in mm. Use a new output directory for each run. The default
selection maximizes modeled runtime. Read the returned metrics and assumptions,
then offer alternatives, for example `python choices18g.py run18h 3 loss_W`
for lowest worst-line loss. The exact boards are in `run18h/selected/`.
Keep any matching KiCad project file with its board. The ledger can contain
multiple BOMs per placement, so use the exported board for the chosen BOM.

Report uncertainties and verification gaps alongside the recommendation.
These are research layouts. A DRC pass does not qualify the controller,
assembly, battery life or board for manufacturing. See the
[component validation](../research/physics/converter-m18g.md) and
[field extraction benchmark](../research/physics/converter-m18h.md).
