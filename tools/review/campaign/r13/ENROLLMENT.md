<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R13 enrollment

Two matched starts per circuit, 32417 and 65519. The two starts reuse
the same circuit. There are four independent circuit examples, with
two in each size group, so report individual outcomes.

| Circuit | PCB digest prefix | License | Movable | Fixed | Total footprints | Copper layers | Imposed test |
|---|---|---|---:|---:|---:|---:|---|
| humidity | 868d5801 | MIT | 14 | 7 | 22 | 2 | Regulator supply, clock into sensor data |
| flyup | 8206e7b9 | MIT | 14 | 6 | 20 | 2 | Boost on-state current, commutation into feedback |
| serial | f1e8e0d2 | MIT | 39 | 8 | 47 | 4 | Expansion supply, module bypass into USB |
| touch | 9a391d4e | CC0-1.0 | 39 | 4 | 43 | 2 | Split controller supply, bypass into sample input |

The footprint count includes padless artwork outside the placement task.
The radio module remains at its original interface. The human layout
is the original saved PCB from the same project as the neutral start.
The load walks, heat inputs, slew rates and selected pins are
[comparison assumptions](terminals13.json). Use [the separate source
list](sources13.json) for electrostatic comparisons. None of these
tests qualifies high voltage clearances, sensor performance, antennas,
protocol operation or complete product behavior.

## Separation

Selection used previously screened public projects, stratified by free
component count and chosen for distinct functions with usable probes.
They were already in the R12 supply inventory. Native source eligibility
included zero errors and opens on saved human copper, plus parity of the
physical pin partition with exported schematic XML. This selects for
viable human boards. No authored result or field outcome was used for
enrollment. Unseen means absent from the prior layout campaigns.
Pretraining exposure is unknown. Pin group, pinned graph and topology
fingerprints were checked against the earlier history and both R12
panels and compared within this sample.

## Reconstruction with the research files

Use the campaign Python environment with R9 corpus and briefs, R10,
R11, R12 and Haslam available on the module path. The screened native
sources, private project sidecars, enrollment directories and release
artifacts are separate. In a fresh workspace run the equivalent of

```sh
python "$r10/ports10.py" "$r13/terminals13.json" "$pool1" "$pool2" --out build1
python "$r12/sources12.py" build1/public.json "$r13/terminals13.json" enroll \
    "$r9/corpus/history9.json" --earlier "$public01" "$public02" "$public17" \
    "$r11data" "$r9corpusdata" "$r9briefdata" "$r12placementdata" "$r12drawingdata"
python "$r13/enroll13.py" enroll
```

The pools are the two R12 inventory screen directories. Earlier data
arguments point to their respective fixture directories. The actual
run used the frozen R10 end17 source. The later optional fixed overlap
parameter is unused on every input here. [The audit](enroll13.py)
pins the original enrollment and both electrical declarations. It
checks every sealed file and rebuilds the requested probes independently
of solver results. Different CAD and library environments can alter
the blank serialization. A changed digest needs separate provenance.
