<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Checking a board with heat supplied

The [author replays](OWNER.md) asked about applied currents, injected
signals and coupling. Their input did not include any device watts
flowing into the board. Cool copper under the declared loads alone
cannot justify a preference on whole-board heating. We added the
**original enrolled component-to-board powers and cooling** to each
of the 44 starts with two strict distinct drawings. No new model was
involved. This reused the existing loads, blank, placements, charge
sources, copper and refill receipts. No author saw a competing layout.

[Build the measurement](review_heat14.py) from the fixed thermal
declaration in the original manifest. Use the layered thermal solve
on the full conductor contours, at the original electrical requests
of 0.50, 0.25 and when reached 0.125 mm. Bound the peak rise for both
area-weighted and equal-per-numbered-pin heating, except where
individual fractions are fixed. Require a separated advantage for one
real drawing, including the refilled project. [Check it](judge_heat14.py)
against the independent paired thermal intervals. Preserve missing
comparisons. The separate area/split sensitivity treats partial
substrate cells differently and cannot fill missing primary evidence.

## Initial delivered-client measurement

Of 44 tested pairs, 35 gave a complete 0.12.7 portable reply. Five
were held for charge and four had an unresolved paired field. Six
were already held without the heat request. Three new holds were
on Register. Every preexisting shared measurement matched the
electrical-only report. In the 35 clear replies the only differences
in named choices were 71 contact decisions and 21 board-rise decisions.

| Reference | Confirmed | Opposite | Unconfirmed | Missed | Unresolved | Held |
|---|---:|---:|---:|---:|---:|---:|
| Primary | 10 | 0 | 11 | 3 | 11 | 9 |
| Alternate thermal model | 17 | 0 | 4 | 4 | 10 | 9 |

All eleven unconfirmed choices in the first line lacked matched primary
coverage. Across 34 drawing readings with both estimates, the median
absolute difference of midpoint temperatures relative to the primary
rise was 5.33% and the maximum 7.69%. Repeated geometries and related
circuits contribute multiple readings. The secondary comparison on 70
readings gave 4.68% and 6.79%. Changes of grid, boundary conductance
and device heat partition remain modeling uncertainties.

On R14's 18 actual pairs the estimate provided four confirmed
directions, five with missing primary evidence, one missed and four
unresolved. Four were held. With the temperature information supplied
the author could select one of two possible wins against all eligible
Astra layouts, Clip 38867. The choice on Rails 12721 stayed unresolved.
The only possible temperature win over R13 also stayed unresolved.
These choices do not modify [the earlier selection experiment](PICKED.md).
The median measured field time was 60.6 seconds across all 44 pairs
and peak process memory 663 MiB. The original no-heat median was
65.6 seconds on a shared machine under different concurrent load.
There is no controlled speed claim from this difference.

## Why two pin distributions

Gain 12721 illustrates why the application must describe actual
contacts. The first R14 design had 9.900–10.042 K primary board rise
and the revision had 10.067–10.165 K. With only equal-pin heating
the local calculation reversed the ranking, 10.463–10.483 K versus
10.435–10.456 K. Area weighting alone gave 10.452–10.521 K versus
10.614–10.648 K. Once the compact client included both hypotheses,
the ranges overlapped. The board-temperature preference was withheld.

## Iteration on Register

The 0.12.7 primary thermal pair can respond to an allocation failure
by using coarser regular background cells while preserving conductor
boundaries. The third thermal sample requested the original, oversized
background again. The contour-only mesh in these six drawings has
76,114–79,070 unknowns. Regular spacing of 0.466 mm exhausts capacity
even with the layered method. But there is room to refine beyond the
accepted 0.932 mm grid. [The third sample](../../../../haslam/src/haslam/review/heat.py)
now bisects the interval in log spacing only after a grid budget refusal.
No temperature enters that decision. All earlier accepted measurements
remain in the interval. The new sample must use a different mesh with
more triangles. It uses the original third electrical pitch and the
same powers. The confirmation records both the refused and accepted grids.

One secondary contact calculation also showed a very small recursive
residual and an explicit relative residual of 1.109 × 10⁻⁶, outside
the original tolerance. [The layered iteration](../../../../haslam/src/haslam/review/heat_layered.py)
can restart once from the actual residual on the original matrix,
using the remaining iterations. The explicit relative residual on the
probe fell to 3.957 × 10⁻⁷ after two further steps. No tolerance,
capacity, energy or iteration limit changed. [Tests](../../../../haslam/tests/test_review_r14confirm.py)
use a two-sheet analytic temperature, a simulated drift, an irreducible
residual, a failed physical input and unchanged or coarser grids.

Recheck every original pair using the installed 0.12.8 package,
separately from the original release. [Compare every earlier
measurement](thermal_retry14.py), retain every held observation,
and [run a direct factorization](thermal_equations14.py) on the
same Register contours and heat sources. These are regression checks
on known layouts. They do not expand the fresh holdout.

```sh
python review_heat14.py "$WORK" "$GRADE" "$WORK/own-heat128" "$PYTHON" "$CLI" --version 0.12.8
python judge_heat14.py "$GRADE" "$WORK" "$WORK/own-heat128" decisions heat128 --version 0.12.8
python thermal_retry14.py "$WORK" heat128/changes.csv
python -I thermal_equations14.py "$WORK/own-heat128" check-lu --board register
```

For the original measurement use the 0.12.7 tool, folder `own-heat`
and omit the version switch. Use the [frozen decisions](PICKED.md)
from the no-heat run. Use the installed 0.12.8 wheel for the last
command. The portable screen itself does not need the grading directory.

## Packaged 0.12.8 recheck

All 44 comparisons used the same drawing identities, electrical inputs,
heat deposits and cooling. Seven additional grid confirmations used
122,269–124,877 triangles at the unchanged 0.125 mm electrical request.
All 35 cleared replies stayed clear. Three of the nine held replies
cleared, two for R14 and one for R13, all on Register. Six stayed held,
including one Register pair with unresolved polarity. **All previously
available measurements matched**, including when an earlier hold had
used a different display order. The median observed solve time was
58.54 s and peak resident process memory was 715.1 MiB. Timing here
includes different concurrent jobs.

| Reference | Confirmed | Opposite | Unconfirmed | Missed | Unresolved | Held |
|---|---:|---:|---:|---:|---:|---:|
| Primary | 10 | 0 | 14 | 3 | 11 | 6 |
| Alternate thermal model | 17 | 0 | 7 | 4 | 10 | 6 |

The additional choices lack a matched reference. They do not increase
the count of verified directions. The corresponding midpoint errors
on the previously supported drawings are unchanged. R14 alone has
four confirmed primary directions, seven unconfirmed, four unresolved,
one missed and two held among 18 pairs.

The independent sparse factorization compared 17 meshes from six
Register drawings with two heat distributions each. Across 34 solves,
the largest absolute discrepancies were 1.38 × 10⁻⁸ K at the peak
and 3.30 × 10⁻⁸ K at any contact, rounded upward. In one case the
true residual was 1.356 × 10⁻⁶ after the recursive test stopped.
The bounded restart reduced it to 3.395 × 10⁻⁷. This checks linear
algebra against direct factorization on the **same discrete system**.
The independent board and contact models still differ by several
percent. No measurement here establishes junction temperature.
