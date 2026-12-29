<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Check circuit behavior on a saved layout

Use this when the task has a trusted HaslamPCB circuit evaluation. The
standalone reviewer only reads files. It does not need a simulator or
editor to inspect the result. Run the ordinary copper review separately.

```sh
haslam-review routed.kicad_pcb --simulation eval.json
haslam-review next.kicad_pcb --simulation next.json --before routed.kicad_pcb --before-simulation eval.json
```

The first command checks the evaluated file's SHA-256. A different saved
board needs a fresh evaluation, even if the visual change seems small.
The second checks the design, common testbench, input board, project
rules, supplied pin data, schematic and HaslamPCB simulation source
fingerprint. Use the same simulator and editor versions and settings.
The tool does not attest their binaries. Older results without setup
metadata can be inspected individually.

* Check `coverage`, then `held` on each test. An ideal-only run gives no
  evidence about the placement. Numerical failures, missing facts and
  disconnected pins require investigation. Keep a held result unknown.
* `reported` describes the testbench verdict. Some bounds and models
  are inferred or use priors. Treat them as hypotheses. Open the original
  report for the exact assumptions and any skipped component values.
* A paired measurement shows the change at the typical point and how
  its sampled ranges compare. Use `--limit 0` for the full list. A lower
  peak or delay is not automatically desirable on every test.
* A switch-cell test substitutes switches and an imposed winding current.
  `p_loss` includes device terms and modeled circuit resistance. Changes
  can have either sign. Compare copper using the actual filled paths.
  The circuit estimator uses an ideal reference and coarse pours. It
  cannot resolve interrupted returns, certify EMI or establish regulator
  control-loop stability.

## Generate evidence in a full HaslamPCB environment

This optional step uses ngspice and the full board tools including KiCad.
Use a trusted workspace and trusted inputs. SPICE decks can run commands.
Never run a supplied deck just because it came with a board. Generate one
testbench from the common design, check its assumptions and keep that file
unchanged across layouts.

```sh
python -m haslam.sim.cli testbench source.kicad_pcb -o study.tb.cir
python -m haslam.sim.cli evaluate routed.kicad_pcb --input source.kicad_pcb --testbench study.tb.cir --workdir work-a -o eval.json
python -m haslam.sim.cli evaluate next.kicad_pcb --input source.kicad_pcb --testbench study.tb.cir --workdir work-b -o next.json
python -m haslam.sim.cli questions next.json
```

Ask for the actual operating rails, load steps and switching conditions
when missing. Nominal rail current and edge current need different
models. Use published parasitics or measured waveforms where available.
The comparison is bounded by its input data and the circuit model.
