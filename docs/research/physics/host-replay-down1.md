# Down1 host replay and feedback pickup

The shape-aware run recovered output-path efficiency but increased simulated
pickup. The stage picker had both alternatives available. Its geometric
exposure measure rewarded a shorter and more distant feedback trace while
missing the displacement of the signal's return path.

## Delivered boards

The comparison uses the same imported LM2596T-5 board as
[the held-out acceptance study](accept19n27.md). Down67 is the earlier
delivered board, re-evaluated with the corrected DC terminals. Down86 used
production revision `ee1a8c12`, initial seed 2713, two policy phases and
a 300 s counted-work allocation. The second phase won. These are paired
geometry measurements on one design. The experiment does not isolate
every code change between revisions.

I verified the earlier source and delivered board hashes against the
saved reruns. The project settings matched and no custom rules file was
present. I reopened the new bytes independently, ran matched KiCad DRC,
refilled the zones and used `compare19n6.verify` at 0.32 and 0.24 mm with
half-pitch local extraction, two thickness subdivisions and the same
two-corner setting. All three complete parameter ledgers matched at both
pitches. Each board passed the mechanical and model checks with zero
opens and zero DRC errors. The new layout preserved interface poses and
retained all 78 specialist tracks, zero specialist vias and seven specialist
zones. The complete layout has three vias. No via centre, drill or annulus
overlapped a pad on any board in the outer-pad envelope review.

Values below are nominal at 0.24 mm. Pickup is the estimated peak at the
feedback receiver, before the assumed regulation-loop attenuation.

| Quantity | Human | Down67 | Down86 |
|---|---:|---:|---:|
| DC copper, mW | 2.803 | 4.272 | 3.643 |
| Winding ripple copper, µW | 27.28 | 122.60 | 78.15 |
| Commutated AC copper, µW | 571.22 | 377.81 | 390.92 |
| Rail drop, mV | 4.251 | 6.984 | 3.917 |
| Loop inductance, nH | 10.033 | 5.871 | 5.786 |
| Loop resistance, mΩ | 9.531 | 6.198 | 6.443 |
| Peak feedback pickup, V | 0.295 | 0.208 | 0.438 |
| Overshoot, V | 1.989 | 1.141 | 1.160 |
| Peak junction, °C | 54.75 | 49.59 | 51.88 |
| Trace length, mm | 176.6 | 303.9 | 256.0 |
| Total vias | 0 | 6 | 3 |

At 0.32 mm the DC losses were 2.884, 4.348 and 3.740 mW and pickup
was 0.319, 0.221 and 0.425 V respectively. Down86 reduced DC copper
relative to Down67 by 14.0–14.7% and ripple copper by 35.6–36.3% while
raising pickup by 92–110%. The overshoot ordering against Down67 flipped
between pitches. Do not use that small difference for selection.
Two pitches establish sensitivity and direction here, without proving
asymptotic convergence. Before temperature correction, output-net loss fell
from 2.304 to 0.612 mW while GND rose from 0.700 to 2.114 mW.

The reported width gate passed without warnings or unresolved inputs using
the prior-based threefold current allowance, including a derived 1.464 A
ground check. No tombstone warnings were reported. Mask, tenting, assembly
process and release readiness remain unqualified. There was no scored
operating intent. Both evaluations use the 12 V input, inferred 5 V target,
150 kHz part-table frequency and 0.46633 A load prior. The DC plan carries
power through VIN, SW and ground, excluding FB and ON/OFF. The controller
edge, receiver, thermal and component priors, including 100 nF defaults for
both unspecified polarized capacitors, preclude bench-level predictions.
The actual feedback-divider configuration still needs confirmation.

## Why the exposure price missed

The original square packing produced only one fitting variant. The narrow
host alternatives expanded this to four out of thirteen, yielding 21
candidate combinations, 18 nondominated and six distinct front poses.
Both policy phases and all four restarts retained variant 3.fit. The initial
annealing macro was variant 6, which had no legal origin in the placement
grid. It was replaced during the hold. The exposure regression occurred
at the hold choice between feasible variants 2 and 3.fit.

The default picker considered exposure, loop length, switch copper area,
estimated watts, DC path and ripple length. The geometric exposure score
improved from 5.644 to 3.202. It measures proximity between switch metal
and sensitive tracks or pads. The optional placed-board judge was off.
Post-routing field refinement saw the problem but could only alter the
chosen placement's copper. Its five Down86 evaluations spanned just
0.46498–0.46611 V pickup, compared with 0.22019–0.23160 V in the six
Down67 evaluations. Neither refinement switched away from its parent.

To locate the regression I recomputed the feedback-port adjoint current
pattern and summed its complex product with each pad's saved voltage
perturbation by net. This reconstructed the 10 MHz transfer within
2 nΩ. The table gives complex contributions in mΩ shown as (real, imaginary).
They must be added with sign before taking magnitude.

| Term | Human | Down67 | Down86 |
|---|---:|---:|---:|
| GND | (44.3, 122.9) | (−18.0, −44.6) | (41.0, 118.5) |
| FB | (−6.4, −16.2) | (−16.2, −45.7) | (−2.7, −6.6) |
| Output | (−3.7, −10.4) | (9.1, 22.8) | (11.7, 30.6) |
| Total magnitude including other nets | 101.76 | 72.04 | 150.99 |

The FB contribution shrank as intended. The output contribution partly
cancelled GND in Down67 and reinforced it in Down86. The larger GND
contribution dominated. This is a decomposition of the solved transfer,
not a claim that each net in isolation causes the corresponding voltage.
At 150 kHz the magnitudes were 2.287, 3.563 and 3.322 mΩ. The regression
is in the edge response rather than the fundamental.

One additional uncertainty affects the AC calculation. The production
model placed a grounded logic ON/OFF pin in parallel with the package
ground pin. An isolated rerun removing grounded signal inputs from the
package ground branches yielded 0.307, 0.189 and 0.443 V respectively at
0.24 mm. The order persisted. This was a sensitivity test only.

## Isolated decision replay

A signed shared-path estimate using the source and receiver currents with
pairwise pad distances still preferred 3.fit (3.81 versus 4.49 mm for
variant 2). It missed the return geometry. I therefore held each of the
six candidate poses onto a copy of the cold host and evaluated the cell
excitation on refilled copper at 0.48 mm and 0.24 mm local pitch. Each
probe used two thickness subdivisions and the same corner count. The
switching cell solved in all six. Host routing and re-placement around the
hold were omitted. This experiment estimates the usefulness of early
information, without qualifying the other four poses as complete layouts.

| Variant | Anchor y, mm | Pickup, V | AC loop + ripple, mW | Evaluator s |
|---|---:|---:|---:|---:|
| 2 | 150.8260 | 0.561 | 0.820 | 7.3 |
| 3.fit | 156.6985 | 0.801 | 0.819 | 7.1 |
| 3.fit (production pick) | 157.0735 | 0.838 | 0.864 | 6.3 |
| 4.fit | 151.7508 | 0.233 | 0.695 | 7.2 |
| 4.fit | 152.1258 | 0.265 | 0.665 | 8.2 |
| 5.fit | 153.7510 | 0.505 | 0.849 | 7.4 |

The six evaluation times sum to 43.5 s, excluding hold, refill and
orchestration. Feed modes share a held pose. I reused its AC estimate
across modes and left their feed prices distinct. Replacing just geometric
exposure with simulated pickup moved the pick to the other 3.fit pose.
Replaying with the measured AC copper sum, loop inductance, overshoot and
pickup alongside the DC path and feed price selected variant 2. This
second replay omitted duplicated geometric proxies and uncomputed switch
node loss. It changed the objective set and cannot establish dominance.

Keep the original archive. A useful next test would route distinct
representatives for pickup, efficiency and the original compromise before
committing to one placement. Verify the resulting layouts against the
same full-host models. The partial extraction predicted the direction
for the two delivered alternatives but materially overestimated both
absolute pickup values. The other candidates still need routed checks.

## Corrected package ground replay

Revision 47fc760c now separates the grounded ON/OFF input from the
power return in both AC and DC. At 10 MHz the normalized feedback
excitation drove 0.958 A through the actual package ground and 19 µA
through the control input. A fresh independent refill and matched
evaluation of the three delivered boards confirmed the earlier
sensitivity experiment. At 0.24 mm, peak pickup was 0.307 V human,
0.189 V down67 and 0.443 V down86. At 0.32 mm it was 0.332, 0.197
and 0.430 V respectively. Use these values in place of the earlier
package model. The finer down86 result remains 14.72% lower in DC
copper loss and 36.26% lower in ripple copper loss than down67.
The 135% increase in modeled pickup keeps the earlier alternative
relevant. This replay checks model sensitivity and direction across
two grids. It does not verify absolute pickup against hardware.
