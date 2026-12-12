<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter workflow and copper benchmark

This is a software fixture with a fixed outline, abstract ports, an ideal converter, four rails including the returns, and copper obstacles. It has no PD controller, rectifier, switching cells, isolation, component models or qualifying thermal data. It cannot establish mains safety or converter performance.

## Running the paired experiment

Use the environment in [PROFILE.md](PROFILE.md), including the same fork and KiCad. Use new output directories. From the repository root run

```bash
export HASLAM_FR_XMX=512m JAVA_TOOL_OPTIONS="-XX:TieredStopAtLevel=1 -Xms16m"
for p in normal elastic; do
  python tools/research/routing/converter/profile_batch.py "work/$p-base" --path "$p"
  python tools/research/routing/converter/profile_batch.py "work/$p-hot" --path "$p" --hot
done
```

Each batch starts one serial Python routing worker and keeps its KiCad pcbnew bridge alive. One JSON line in jobs.jsonl specifies stage, absolute path arguments and log. response.jsonl records time, budget and idle bridge PIDs. Submit up to 64 stages per worker. Keep the working directory and toolchain fixed. Use separate CLI invocations for less resident memory. External Freerouting JVMs and KiCad DRC commands still run separately. Normal verifies that placement is byte-identical to input. Elastic includes stage synthesis, planning, drawing, finishing, power and checks.

[Per-run measurements](batch-results.csv) cover 0, 1 and 16 mm obstacles, then two repeats of 16. Times below compare the prior 3267b83 standalone median with the median of three 16 mm jobs inside a batch. The first 16 mm job includes the new geometry. The other two benefit from warm caches. Batch time includes worker startup and shutdown. RSS sums the process tree at 20 ms intervals, which can double count shared pages. The sweep runs outside this timing.

| Path and policy | Prior s | First 16 mm s | Median s | Five jobs s | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Normal base | 11.757 | 8.038 | 7.545 | 39.97 | 429.4 |
| Normal hot | — | 8.105 | 7.216 | 40.58 | 435.6 |
| Elastic base | 4.917 | 3.211 | 2.019 | 14.73 | 433.8 |
| Elastic hot | — | 3.441 | 2.030 | 15.87 | 438.2 |

Prior peak RSS was 353.5 and 401.6 MiB respectively. The single batches suggest a 1.5% normal and 7.7% Elastic time penalty for the hot policy. Small differences are within potential run variation. Neither path showed incremental corrections on this workload. Changed widths usually remeshed the net. Exact repeats hit the sheet cache. A separate contact-edge test reused a factor on a 0.01 mm edit and agreed with a cold solve to 1e-9 relative tolerance. One bounded factor per active search preconditions the new DC matrix. A failed residual check forces refactorization. Complex coupled AC systems still solve directly.

## Electrical comparison

The fine check reloads written copper at 0.125 mm requested pitch. It samples 12/48/120/240 V, DC and 50/60/400 Hz, and 5.1/9/12/20 V at 3 A, assuming 90% conversion efficiency. All 768 cases across two paths, two policies and three obstacles passed, with zero DRC errors and opens. The base 16 mm losses were unchanged from 3267b83 at 207.502 and 222.236 mW. The hot 16 mm maxima were 250.242 and 268.057 mW. Comparing those policies changes the load and temperature.

[Hot policy](hot-policy.json) sets ambient_c to 50 and adaptive_mesh to true. Omit ambient_c to retain fixed 20 °C resistivity. Specify hz or up to 16 distinct harmonics with rms_fraction values whose squares sum to one. The example assumes an in-phase fundamental of 0.96 and third harmonic of 0.28 of total RMS input current under sinusoidal voltage. Increase total RMS input current by 1/0.96 for equal real power on AC. DC uses no such increase. Supply actual spectra, terminal splits and temperatures for other designs.

The early estimate uses the allowed hot temperature. Candidate evaluation iterates common copper resistivity against peak rise, with fixed heat-transfer coefficients, up to 12 iterations and a 200 °C ceiling. Frequency scaling preserves skin depth and the ratio of inductive to resistive impedance. Losses add across frequencies. Peak rises sum conservatively and voltage and density peaks combine by root sum square. All tones share the same terminal split. This omits spatial resistivity feedback, cross-net thermal coupling, transient waveforms and enclosure effects.

Same written hot geometry at 12 V, 400 Hz, 20 V output. Each cell is total loss in mW and total mesh nodes.

| Path | 0.25 mm uniform | 0.25 mm feature refinement | 0.125 mm uniform |
|---|---:|---:|---:|
| Normal | 249.827 / 14774 | 250.235 / 23445 | 250.242 / 32369 |
| Elastic | 267.426 / 13108 | 268.034 / 23896 | 268.057 / 36076 |

The feature grid halves intervals near polygon vertices, including contact edges, subject to a grid budget. Dense features can refine whole rows. The fine reference also has a pitch floor for large areas. These are numerical comparisons only.

## Schematic-to-export coverage

A separate run used [converter-test](converter-test/design.py). Copy that directory to a scratch directory of the same name, run prepare.py there and set HASLAM_LAYOUT_SET to power_copper.optimization=/absolute/path/to/policy.json. Use the synth scripts/pipeline.py stages below with the design directory. Size and layout used --time 55. Layout used seeds 1, 2 and 3. Run Elastic separately on out/converter-test.kicad_pcb with --outline fixed --seed 1 --optimization and the same policy. Supply the policy to width_check.py via HASLAM_SET. Timings are single runs including child processes. The exporter ran alongside regression tests.

| Stage | Wall s | CPU s | Peak MiB | Observation |
|---|---:|---:|---:|---|
| Build | 3.685 | 3.404 | 273.8 | ERC and netlist match |
| Board | 1.396 | 1.385 | 328.5 | 7 fixed footprints, project settings preserved |
| Preflight | 16.368 | 14.551 | 549.2 | 13 checks passed |
| Fixed size qualification | 57.713 | 99.150 | 2053.7 | 76 x 20 mm passed |
| Normal layout 1 | 51.731 | 89.950 | 1977.7 | Passed, two more seeds required |
| Normal layout 2 | 53.628 | 90.430 | 2033.6 | Passed, one more seed required |
| Normal layout 3 | 53.905 | 95.825 | 2001.8 | All three passed DRC and width |
| Normal physics | 23.443 | 23.568 | 423.3 | 3 passed, zero limit penalty |
| Warnings | 0.063 | 0.055 | 11.6 | None |
| Review gate | 0.064 | 0.061 | 11.1 | Independent review pending |
| Fab gate | 0.063 | 0.055 | 11.5 | Correctly refused |
| Elastic fixed layout | 5.547 | 5.023 | 510.6 | One seed, clean judge |
| Elastic written width | 1.828 | 1.809 | 189.5 | Passed |
| Elastic excitation and status | 6.499 | 6.607 | 419.9 | Complete, zero limit penalty |
| Normal test export | 15.215 | 14.846 | 251.8 | DRC and 2D passed, 3D failed |
| Elastic test export | 26.293 | 25.638 | 251.4 | DRC and 2D passed, 3D failed |

Normal through warnings took 261.932 s. The normal pipeline runs a budgeted layout search. Elastic here exercised a single fixed layout on the shared generated board. Their timings do not compare equivalent search budgets. The fixture exercises no free placement, variable outline search, switching cells, edge-specific checks, component sourcing or physical testing. The explicit policy check caught three failures on the original narrow starting classes. After increasing input and output classes to 4.4 and 2.3 mm the size passed. This manual change is separate from the matched benchmark.

The standalone fab_outputs.py test used disposable copies, with no release or sign-off. The synthetic BOM is empty. Native rsvg-convert generated the 2D images. KiCad 10.0.4 pcb render exited with signal 11 for every view even though fab_outputs.py returned success with warnings. Inspect fab-report.json before relying on optional outputs.
