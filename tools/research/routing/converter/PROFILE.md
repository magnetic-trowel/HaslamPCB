<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Converter routing profile

The test has three fixed ports, four conductors and zero, one or sixteen millimetres of obstruction. It represents the converter as an ideal block with 90% assumed conversion efficiency and the USB-C load as 3 A at each voltage. The stage synthesizer found zero commutation cells. There are no placements to anneal, rectifier waveforms, magnetics, isolation barriers, thermal interfaces or PD controller. Times cover the board fixture from placement through routing, power optimization and KiCad checks. They exclude schematic creation, compilation, downstream fabrication and the additional validation sweeps.

## Reproduce

Use KiCad 10, the Haslam environment with psutil, and the Freerouting fork pinned in bench/freerouting.ref. Use an absolute PYTHONPATH. The output directory must be new. From the repository root run

```bash
export PYTHONPATH="$PWD/haslam/src:$PWD/haslam/tests:$PWD/tools/research/llm-design/synth/scripts"
export OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=2
python tools/research/routing/converter/profile_routes.py work/run16 --length 16 --small-jvm
```

Repeat for lengths 0 and 1 in separate directories. For the control run this same script against a3abe4a without --small-jvm. The fixed placement must be legal and byte-identical to the original input. The script fails on stage synthesis errors, which the default CLI can otherwise continue past. Review summary.json alongside normal.json, copper.json, elastic.json, timing.csv and the per-net CSVs. The normal path runs place, route.cli and the vector power pass. Elastic uses fixed outline and default auto ground, stage synthesis and finishing. Both use policy.json and seed zero.

## Results

[Stage measurements](profile-results.csv) come from Linux, Python 3.12, KiCad 10.0.4 and fork 37b1a8b compiled with JDK 25 using the 2.5.0 release dependencies plus JTS and Commons Numbers. Separate CLI processes, warmed Numba cache for the repeated obstacle, fresh stage directories, no step cache. Placement was timed separately on identical inputs with the same unchanged placer. The table takes the median of three 16 mm runs, summing stage times within each run. Peak RSS samples every 20 ms across the process tree, so shared pages may count twice and short peaks may be missed. Do not compare one-off cold compilation against a warm run.

| Path | Wall s | CPU s | Peak MiB | Worst four-net loss at 0.125 mm requested pitch |
|---|---:|---:|---:|---:|
| Normal control | 12.088 | 11.799 | 372.3 | 207.5 mW |
| Normal updated with small JVM | 11.757 | 10.128 | 353.5 | 207.5 mW |
| Elastic control | 6.245 | 5.687 | 412.4 | 232.2 mW |
| Elastic updated | 4.917 | 4.385 | 401.6 | 222.2 mW |

Normal wall times overlap. Its CPU and memory changes include the optional 16 MiB initial heap, 512 MiB heap cap and first-tier Java compilation. These settings can hurt long jobs and exhaust the heap on larger designs. They are confined to this benchmark. Median Elastic plan time fell from 1.164 s to 0.255 s, including changes in routing decisions. Elastic power finishing still took 1.903 s including a KiCad check.

The via search batches candidates and partitions very uneven lengths by exponent before exact distance checks. In [a separate synthetic test](reach_stress.py), a 1,200-site by 1,200-segment query with one long diagonal, the same ordered arrays took about 10 ms and 122 MiB process peak versus 614 ms and 333 MiB. An all-short query went from 6 to 9 ms. These are individual stress measurements. They do not predict total board memory.

## Electrical checks

For each layout the sweep uses 12, 48, 120 and 240 V, DC and sinusoidal 50, 60 and 400 Hz, and 5.1, 9, 12 and 20 V output. The same layout is rescored across 64 points. Nominal input RMS current is output power divided by input voltage and 0.9. The AC sensitivity run additionally divides by displacement power factor 0.8. No harmonic model is assumed.

The [per-layout electrical results](profile-electrical.csv) show that the normal path passed 192/192 before and after. With default ground handling the Elastic control passed 128/192. On the clear board it produced 17 GND vias and VBUS failed at 30.47 mV, 9.95 K rise and excessive current density despite clean DRC. The previous ground-disabled probe did not expose this. Automatic routing now keeps local loops and lets the power planner handle unpoured two-terminal returns. All three updated boards have zero vias and pass all 192 cases per path with clean KiCad checks. Explicit ground schemes remain available.

Across the updated layouts, reducing requested pitch from 0.25 to 0.125 mm changed individual conductor loss by at most 0.33%. The mesh caps cell count, so requested pitch is a lower bound on actual pitch. This compares discretizations of the same model. Track-only temperature uses the existing fin model and does not independently converge with the sheet mesh.

At PF 0.8 both paths still pass at 20 °C. Scaling uniform copper resistivity to 60 °C with fixed currents and cooling increases loss and drop by 15.72%. Six normal and nine Elastic cases cross the 22.5 mV design margin, all at 12 V AC and 20 V output. The peaks are 22.73 and 24.51 mV, within the raw 25 mV limit. This is a sensitivity check for via-free copper, independent of routing. The actual conductor temperature and AC waveform need measurement or a coupled model.
