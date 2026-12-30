# Supplementary thermal check

These scripts read sealed R12 records. No primary score, support, or nomination changes.
Run in the grading environment with this folder beside the original judge modules.

```bash
python -m unittest test_area12
python warm12.py "$RUN" "$PLAN" "$RESULTS"
python balance12.py "$RUN" "$RESULTS" "$SUMMARY"
```

For a long run split those same sealed records by worker using `--workers 3` and
`--division 0`, `1`, and `2`. Wait for every worker before summarizing. Use a
new output directory for each source run. Do not split while the list of probes
is changing.

## Scope and assumptions

Original CAD, measured field supports, operating evidence, mesh hashes, stack
and solver versions remain binding. Only evaluate records with an electrical
terminal solution. Reconstruct one DC load from the original branch resistances
and incidence matrix, referencing each active island independently. Compare
per-net and total power to the original solution. Reject inconsistent replay
using the frozen solver consistency tolerance. No new electrostatic, magnetic
or AC solve is needed. The copper power includes the declared DC load only.
The supplementary model does not support PWM drives.

The same solver window and discretization are used. The laminate comprises
the board outline minus NPTHs. Actual clipped cell area determines convection
on both outer faces and dielectric conductance. Substrate connections use the
intersection length of the shared face. The effective copper bar width is
limited by that face. Intercell distances remain one pitch. Plated holes retain
the original barrel plus full dielectric approximation. No edge convection or
junction-to-case model is assumed.

Every watt is assigned to supported cells. A branch splits Joule heat across
its endpoint cells in proportion to laminate area. Part heat follows the
intersection of wetted pad geometry and electrically represented cells. A
secondary sensitivity splits branch power equally across supported endpoints
and each part's heat equally over supported pad cells. No heat is moved to a
nearby unrelated conductor. Failed balance, off-substrate branches with no
supported end, disconnected cut cells or missing heater contacts are withheld.

The interval encloses both depositions at both pitches of a declared scope.
Its median uses only the two area-weighted temperatures. Paired directions
require separated intervals. Report primary gaps, temperature sensitivity
and unchanged mechanical/DRC eligibility separately. Partial results provide
evidence about temperature only and confer no extra primary Pareto credit.
Thermal rise is a steady board estimate subject to the declared heat inputs.

For a separate check of passive disconnected fragments, see the
[split-cell diagnostic and tests](SUPPLEMENTS.md). This leaves the original
area solution, including its unresolved cases, unchanged.
