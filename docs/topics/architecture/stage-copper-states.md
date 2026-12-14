# Multi-terminal copper experiments

Use this opt-in path for an already connected conductor. Reserve space for
other nets, approaches, clearances and manufacturing constraints before
passing in the allowed polygon. It must overlap the fixed conductor.
This module cannot decide which net should own shared space.

```python
from shapely.geometry import box
from haslam.stage.copper_states import StateWindow

fixed = box(0, 1, 8, 2)
lands = [box(x, 1.1, x + .5, 1.9) for x in (.1, 3.75, 7.4)]
window = StateWindow(fixed, box(0, 0, 8, 3), lands,
                     [[2, -1, -1], [2, 0, -2]],
                     pitch=.05, minimum=.2, thickness_mm=.035)
trial = window.propose()
print(trial.area_mm2)
```

Lengths are in mm. Positive currents enter ideal equipotential contacts.
Provide balanced amperes and include zeros for idle contacts. For a bound
exit window use StateWindow.from_exit_window with explicit electrical lands
and the None key for the exit. Never infer current from pad size.

The sheet solve contracts contacts, grounds one node and factors the sparse
conductance matrix once for all loads. For square cells the link conductance
is thickness divided by resistivity in consistent units. At fixed terminal
currents, the physical flow minimizes total resistive loss. An old flow is
still feasible after adding copper, so the minimum cannot increase. This
justifies using the whole attached, feature-filtered region for the DC
reference. It does not guarantee individual drops, peak temperatures or
switching performance. The raster has a 100,000-cell resource guard.
It raises on oversized problems instead of silently cropping geometry.

Convert additions to zones only where the priority is free. Refill, check
connectivity, preserved geometry and DRC, then measure the actual fill at
two or more pitches. Use screen_gain to compare with the original.
Optional trim_trial ranks copper by dissipation across states, scaled by
the observed mesh spread in watts. Refill and solve again. Use
unresolved_change to screen each state for loss, drop, path rise and limit
crossings. Mesh spread is a sensitivity check, never an engineering tolerance.
Check whole-board heating and application-specific constraints separately.

Run tools/research/elastic/stage_states_bench.py with a fresh output path
and --trim for a procedural comparison. Only specify --area to study
allocation under a deliberate budget. Production synthesis is unchanged.
