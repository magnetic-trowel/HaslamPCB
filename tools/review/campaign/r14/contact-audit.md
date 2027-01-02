<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Chime contact audit

The human reference and all three human-placement reroutes have a
**real overlap of the drawn assembly courtyards**. The probe land and
the nominal package drawing are separated. The gate correctly caught
a courtyard conflict, but its area estimate is low and the label
`body` can be mistaken for a physical package collision.

## Which geometry triggered the hold?

[The independent referee](../r10/referee/native10.py) uses
`_geometry` to compare the front courtyard when present and a body
fallback otherwise. Both footprints here have a courtyard. Both have
an empty body fallback in the benchmark reader. The test used no
approach polygon. A web of ground copper or a different trace route
cannot change this result when the poses stay fixed.

| Front-side source | Origin in mm | Rotation | Relevant local primitive |
| --- | --- | ---: | --- |
| U1, Package_TO_SOT_SMD:SOT-23-5 | (104.294818, 67.396373) | 90° | 16 F.CrtYd lines, corner (−2.05, −1.5) mm |
| TP_VBUS1, TestPoint:TestPoint_Pad_D1.0mm | (102.5, 70.4) | 0° | F.CrtYd circle centered at (0, 0), radius 1 mm |

The audit uses the centerline boundaries that enclose each courtyard.
The 0.05 mm drawing strokes are not additional clearance. With board
y increasing downwards, the 90° transform maps local (x, y) to (y, −x).
The nearest U1 corner lands at (102.794818, 69.446373) mm. Relative
to the circle center this is (294818, −953627) nm. Its exact squared
distance is 996322108253 nm², less than the squared radius of
1000000000000 nm². The corner penetrates the circle by **1.840640 µm**.
The sign follows directly from integer arithmetic, without tolerance.

### Why the very small reported area?

* The reader approximated the circle with 71 chords. The two relevant
  vertices, relative to the test point after reflecting y and snapping
  to nanometres, are (325801, 945439) and (240968, 970533). Intersecting
  their chord with the two rectilinear edges gives a right triangle
  with snapped legs 3303 and 977 nm. Its area is 1613515.5 nm²,
  or **1.6135155 µm²** (0.0000016135155 mm²). This reproduces the gate.
* The independent calculation keeps the circle. Only two incident
  edges intersect it. For x from 294818 to √(1000000² − 953627²) nm,
  the cap height is √(1000000² − x²) − 953627 nm. Bounding the decreasing
  height on 65,536 strips with integer square roots, including the
  remaining fractional strip, puts the area between **5.96829 and
  5.96848 µm²**. The chord error changes magnitude, not the sign.

U1's F.Fab polygon stays at least 1.203627 mm away in y from the
test point's entire courtyard. The roundrect copper pad bounds on U1
and the 1 mm diameter test land are separated in y by at least 0.703627 mm.
The test land is 0.498159 mm clear of the U1 courtyard at the nearest
point. This is not a 3D probe access test. No probe envelope, assembly
tolerances or approach specification were supplied. The frozen hold
remains. A future report should expose the exact geometry sources and
separate courtyard, nominal package, copper and requested probe evidence.

## Scope of other holds

The other recorded mechanical exclusions were four distinct Rails
layouts. An independent rectangle/rectangle or rectangle/circle check
on the actual courtyard lines and circles confirms every reported
courtyard pair in those layouts.

| Rails slot | Intersecting courtyards |
| --- | --- |
| 58309 raw | R6–C1, D1–C2 |
| 58309 retry | D5–R4 |
| 12721 instruct | D8–D7, R6–R5, R5–D6 |
| 58309 instruct | D8–U3 |

The last also has four inferred J2 approach conflicts with TP3–TP6.
Removing those approach proxies alone would leave its courtyard hold.
These tests do not establish physical package collisions on Rails.

The primary ledger records two negative mechanical flags. The ablation
ledger has three, including the same Rails raw result. The host ledger
has the three Chime holds. The 80 feedback, nine pour and 210 controls
rows have no recorded negative mechanical flag. Missing submissions do
not count as passes. This checks reported holds only, not false negatives
on unflagged layouts. No board was promoted or regraded.

## Reproduction

Use the benchmark Python environment with the Haslam S-expression
reader on PYTHONPATH. [contact-audit.py](contact-audit.py) reads original
serialized primitives, calculates distances without the referee's
polygon engine, and checks the file hashes in the existing gate ledgers.
The audit is deliberately limited to the identified pairs and shapes.
Unsupported rotations and outline types cause an error.

```sh
python contact-audit.py
python contact-audit.py "$runner" "$grade" "$lead"
```

The first command checks front-side quarter turns, mm to nm conversion,
exact tangency and perturbations, chord area reconstruction and square
scaling of area bounds. Both commands passed on the archived inputs.
