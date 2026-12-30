<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Placement with a common router

**Keep the literal model placement in play.** R12 submitted one additional
strict layout compared with both R11 and the plain author. On distinct
matched starts it usually increased the inductance of the driven loop.
A measured benefit on receiver capacitance often coincided with worse
copper loss or magnetic coupling.

See [study design](REGISTRY.md), [individual directions](placement.csv),
[native and cost ledger](NATIVE.md), [frontier](front-placement.csv),
[axis leaders](front-placement.leaders.csv), [routing audit](ROUTING.md)
and [comparison scripts](COMPARE.md). These are the blank placements,
separate from [freehand drawings](DIRECT.md) and [routed edits](SHARED.md).

## Where proposals were lost

Every arm used the same 20 circuits, two routing seeds and two
opportunities per start. The model arms shared the original drawing.
A stricter gate can remove a submission which passed the local editor.
Evidence columns require the selected submission to pass. Finite volume
(FV) checks independent contacts and current spread. A complete primary
measurement also requires matched field supports, electric probes and
steady thermal evidence. The last column uses an alternate grid ladder
over submitted designs and is **not** cumulative.

| Arm | Any strict /40 | Submitted | Strict | FV | Complete primary | Complete on nominee support |
|---|---:|---:|---:|---:|---:|---:|
| Plain author and native retry | 22 | 26 | 22 | 22 | 9 | 8 |
| Same drawings, measured selection | 22 | 24 | 20 | 20 | 8 | 7 |
| Construction without an author | 17 | 14 | 12 | 10 | 4 | 2 |
| Fitted first drawing and pin seating | 26 | 24 | 22 | 21 | 6 | 7 |
| R11 | 26 | 24 | 22 | 21 | 8 | 7 |
| R12 | 27 | 25 | 23 | 21 | 8 | 6 |

In the R12 and plain author comparison, 19 passed strict gates in both,
four only with R12, three only with the plain author and 14 in neither.
R12 gained one on small boards, lost one in the middle and gained one
on the largest group. Its strict starts above 25 movable parts came
from five circuits, with 28, 29, 38, 38 and 49 movable parts. Neither
approach closed the 81- and 88-movable boards. The circuit-level test
does not support a yield advantage. Different operating budgets matter.
The median R12 workflow took 634 serial seconds versus 360 unaided.

The [conditional retry](REGISTRY.md#conditional-retry-experiment-0930-utc)
switched to the constructor on 21 literal starts and 14 fitted starts.
Literal reset used 1,703,420 gross tokens, 14,311 serial seconds and
submitted 21 strict results, one fewer than the plain author. Fitted
reset used 1,871,295 tokens, 22,527 seconds and submitted 22 strict
results, one fewer than R12. Both were predeclared replays after
generation. Neither supports replacing all retries after an initial
failure with automatic construction.

## What happened on actual copper

The table counts R12 **lower / higher / overlapping**. Each comparison
requires the same offered load, matching support and separation across
the participating models. Copper loss uses the field and FV solves.
Loops and mutual use the partial element equivalent circuit (PEEC)
field model. Receiver probes use two electrostatic representations.
Individual probe counts can exceed board pairs. Thermal evidence can
be missing on a pair with complete electrical evidence.

| Other layout and support | Distinct electrical pairs | Loss | Drive L | Absolute mutual | Receiver C | Primary heat |
|---|---:|---:|---:|---:|---:|---:|
| Unaided, primary | 9 | 3/5/1 | 1/6/2 | 2/7/0 | 7/4/1 | 3/1/2 |
| R11, primary | 5 | 1/3/1 | 0/4/1 | 4/1/0 | 6/1/0 | 2/2/0 |
| Human, primary | 11 | 3/8/0 | 7/4/0 | 5/4/2 | 11/5/0 | 1/6/0 |
| Unaided, nominated | 13 | 4/8/1 | 1/10/2 | 5/8/0 | 9/4/3 | 3/1/1 |
| R11, nominated | 7 | 1/5/1 | 0/6/1 | 3/3/1 | 7/2/0 | 2/2/0 |
| Human, paired | 17 | 6/11/0 | 12/5/0 | 9/5/3 | 16/10/0 | 2/5/0 |

The supports are different views of the same experiment. On primary
grids, R12 versus unaided had 19 absent pairs, two gate holds, one
FV failure, four unmatched field pairs and five identical layouts.
Of the remaining nine, three had only electrical evidence, five complete
pairs traded objectives and one complete pair was unresolved. On
nominated grids the four unmatched field pairs became measurable,
but the set of complete thermal pairs changed. All five complete
comparisons showed tradeoffs. In neither view did either method
dominate on a distinct fully measured pair.

On the 13 distinct nominated pairs, median PEEC loss rose 6.5% and FV
land loss rose 5.0%. Median drive inductance rose 11.8% and absolute
mutual rose 29.7%. Area alone understated the problem, rising 6.7%.
Sense error fell on three, rose on seven, overlapped twice and showed
one reversal across models. For RMS current density, five fell, six
rose and two overlapped. For mesh-sampled peak density those counts
were two, three and eight. Of eight comparable via dissipation probes,
five rose and three overlapped. A change in the loss allocated to a
pour can also reflect current moving from one path to another. The
[per-start ledger](placement.csv) retains fill, non-fill, overlap,
via, receiver, source, exterior and return probes separately.

### Sensitivity beyond the primary measurements

[Alternate contacts](referee/SUPPLEMENTS.md) retain each original failure
and apply the same contact representation to both layouts. The independent
thermal test used 337 area solves and 78 split solves over 415 placement
probes. Comparing the extended set gives the following counts. The
three entries within an axis again mean lower, higher and overlap.

| Baseline | Absent | Held | Identical | Distinct | Loss | Drop | Area or split rise |
|---|---:|---:|---:|---:|---:|---:|---:|
| Unaided | 19 | 2 | 5 | 14 | 5/8/1 | 6/7/1 | 3/6/5 |
| Historical human copper | 15 | 6 | 0 | 19 | 7/12/0 | 6/13/0 | 8/10/1 |

In particular, the three cooler R12 results among five thermally complete
nominated pairs cannot justify a general cooling claim. The wider check
finds six hotter cases. Human references are the same saved boards on
both seeds and must never be counted as independent authoring trials.
See also the [memory hold](referee/SPARSE12.md).

## Examples with competing effects

* **Highside, seed 50627, 18 movable.** Compared with the plain author,
  R12 reduced PEEC dissipation from 353 to 224 mW and primary temperature
  rise from 18.7 to 13.4 K. Inductance grew from 3.76 to 8.02 nH and
  absolute mutual from 0.134 to 0.260 nH. Both named receiver capacitances
  fell. The signed voltage effect also depends on the drive and load.
* **Servo, seed 50627, 18 movable.** Loss increased from 5.41 to 19.9 mW
  and inductance from 12.4 to 17.9 nH. Mutual fell from 1.19 to 0.76 nH.
  The primary thermal comparison is missing. Retain the literal route.
* **Beacon, seed 50627, 28 movable.** Inductance rose from 27.8 to
  42.4 nH. Loss rose from 5.37 to 5.57 mW. Receiver coupling fell from
  0.617 to 0.262 fF. A small capacitive advantage alone can be misleading.
* **Stepper, seed 31847, 22 movable.** On common paired supports this was
  the one R12 result dominating the qualified as-saved human layout on
  the primary axes. Loss fell from 122 to 57.8 mW, inductance from
  31.44 to 3.40 nH and primary temperature rise from 74.0 to 54.4 K.
  Copper area grew from 582 to 2,476 mm² across layers, peak via current
  from 0.65 to 0.8 A and via loss from 0.437 to 2.92 mW. One source
  capacitance increased. Including these costs changes the conclusion.

## What survived selection?

The matched primary pool had nine starts across five circuits with
multiple eligible designs. Excluding the human reference left 43
distinct layouts in those starts. There was one dominance pair, 80
tradeoffs and six unresolved relations. Adding electrical exposure
retained all 43 with 83 tradeoffs and four unresolved. On the independent
all-candidate supports 47 of 47 remained. This is an observed, finite
set. Sparse common support and additional objectives both make dominance
harder to establish.

R12 reached 12 primary survivors, showed 11 and selected seven. Of
seven unique loss leaders in that pool, R12 generated two and submitted
one. It generated one of six drive-inductance leaders and shortlisted
none of them. Of eight receiver leaders it generated two and submitted
one. The first problem is generating complementary candidates. The
second is losing them before the designer sees the choices. Keep a
clean literal baseline, explore actual return geometry before settling
poses and include a drive inductance check separate from loop area.
Do not solve this with a fixed score or another global width rule.

## Reproduction

Use [the common steps](COMPARE.md) and the sealed routing and area ledgers.

```sh
python evidence12.py placement "$work/selection/pins.json" placement.json "$grade"
python front12.py placement "$work/selection/pins.json" front-placement "$grade" --choices "$work/routed12/selections.json"
python effects12.py placement "$work/selection/pins.json" "$panel" "$heat" matched-placement routed
python directions12.py matched-placement.json placement.csv
```

* Primary evidence SHA-256 `7216ecc93920166e2a09d90d32ddead35577d14dcacfe4dfad477f1c66c2e970`
* Matched evidence SHA-256 `945f66d3b8c17706408a687f57470f182d57c9368103aea7503dfd02a0beee09`
* Front SHA-256 `366c26c0e043f492a9446cc912a61ce0fc7d0853f4da86d1316cfe524186ce14`
