<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Routing and guidance experiments

## Development before the R14 placement freeze

Recover each verified R12 placement, compare actual opens within a board
and start, then replay on the blank. Use the [pressure replay](../r13/REPLAY.md)
outputs from the earlier campaign as the input ledger. On the review
source path and with the R13 campaign folder importable, run

```sh
python access14.py "$r12/runs" "$r13/pressure.json" development.json
```

This checks 215 unique placed files on 20 earlier circuits. Run the
same candidate through two distinct tests. The R13 spanning tree
estimates pressure from clearance shortfalls. R14 also fits class-width
round traces on real pad outlines, tests local exits and resolves clashes
between provisional wires. Use one provisional face per path. A spoke
goes one trace pitch beyond its pad box. A missing witness is inconclusive.
Through holes and via routes, especially for planes, need a real router.
In this replay, both geometric calculations together took a median
131 ms excluding snapshot loading, the fitter and actual routing.

| Signal | Agree | Reverse | Tied forecast | Agree if only one connected | Reverse if only one connected |
|---|---:|---:|---:|---:|---:|
| Original spacing pressure | 149 | 100 | 0 | 81 | 39 |
| Unescaped pins | 57 | 48 | 144 | 29 | 8 |
| Unjoined tree branches | 128 | 97 | 24 | 65 | 39 |
| Sum of unjoined straight distances | 146 | 101 | 2 | 71 | 47 |
| Unjoined critical branches | 91 | 114 | 44 | 39 | 53 |
| Pin count first, pressure second | 142 | 107 | 0 | 79 | 41 |
| Pressure times one plus fraction of pins without escape | 149 | 100 | 0 | 82 | 38 |

There were 264 equal-open comparisons in addition to the 249 in the
table. Different pairs share cases, starts and layouts. When considering
new placements retain a checked exact author's drawing first. Try the
last estimate for ordering subsequent experiments. The development
difference is small. Never promote a physical or clearance conclusion
from this ordering. In particular, a plane pin lacking a spoke can
still connect in the fill. Use the identified blocking pads for guided
edits, even if the count has little predictive weight.

The other new candidates try independent coordinate sweeps over the
moving endpoints of declared loops and loads, and proximity to
declared victims. Sweep at the package's actual electrical contacts.
The drive-area proxy uses unsigned triangles. It avoids assuming
opposing lobes cancel. The feed proxy uses squared injection weighting.
The exposure proxy considers projected distance and land dimensions.
The same legalizer checks all results. The host can choose any retained
ID and remains responsible for the actual traces.

The [matched trial](runner.md) uses placement wheel
`ed3fb81f18f763dbc0ceaead3b2ba751e81fe3cdb961f1f1fb447e61d5d03dfa`
from `aff5624d`. R14's [routed offer study](COPPER_PLAN.md) uses
`decc483a89a182b44f63e972945489d45d578d15625a6e6cfc530c86bed6219a`.
The later release adds display and receipt changes. Version strings
alone cannot distinguish these builds.

## Supplemental interventions

Use [brief14.py](brief14.py) for 24 separate one-shot Astra calls with
the exact [first placement instructions](../../../../plugins/haslam/skills/review-pcb/references/first.md).
The rest of each common problem, model configuration, response format
and restrictions on tools are unchanged. Digest of the full prompt
digest list
`1d3a08d3a7966129c92b35a5d31f6d89ee1501315e8dbda7b85ed2c083a6da86`.
New calls sample model variation. The same seed controls the placement
and routing software, not sampling inside the model.

Use [ablate14.py](ablate14.py) as a separate native run. Keep all
attempts outside the main paired arms. The four comparisons are

* `autonomous` generates a placement from the sealed circuit and probes
  with the frozen R14 planner and an empty pose map. The other arms'
  proposals never enter that construction.
* `alternate` reuses the original model response and asks the same
  frozen planner for the next distinct ID. Compare first R14 plus
  this additional slot to first R14 plus an authored revision. If
  the first ID is absent, do not treat the slot as a new success.
* `instruct` sends only the new guided model proposal to the common router.
* `both` takes the identical guided proposal through R14 first.
  Compare both guided arms to each other and to the original first arms.

The same board and geometry may appear in multiple arms. Match exact
inputs when sharing physical work, charge the repeated work and retain
paired identities. Compare with the published board separately.
