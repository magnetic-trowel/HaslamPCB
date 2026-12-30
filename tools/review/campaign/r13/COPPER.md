<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# What a separate copper proposal contributes

This is a development ablation on a routed parent, after the first
authored placements. The placement campaign did not receive these
results. An edit cannot rescue a failed blank start in that comparison.

## A switching converter

On the first Flyup seed, keep the saved literal route, its exact project,
the registered currents, thermal inputs, victim and operating loop. The
reviewer proposed twenty candidate edits with no additional authoring
call. The three distinct [offers](offers13.py) were chosen before
independent measurement. `first` is the first automatic proposal.
`forecast` is the minimum predicted copper loss where an estimate exists.
`compact` holds compact switch copper. None uses the independent scores
to select geometry. The packaged skill reproduces all three IDs from
the saved review via `--report screen.json --variant all` under
`independent_offers`. Other available options remain selectable.

Two issues mattered. The initial development path passed only the fixture
loop and sense checks. That omitted protection of FB and the declaration
of the compact drain. Discard those results from the following comparison.
Use the full checks from the raw trial in both review and staging.
Second, saving through the native editor rewrote the project settings.
The uncorrected bundles fail the identity check. Save a separate copy
of the same PCB bytes with the original sidecars and repeat all native
checks including refill. The following three copies all passed.

| Dual-grid median | Literal Astra | First | Forecast | Compact | Human as saved |
|---|---:|---:|---:|---:|---:|
| Copper mW | 4.465 | 0.821 | **0.756** | 2.131 | 1.267 |
| Drive nH | 20.291 | 18.937 | 18.797 | 18.937 | **6.225** |
| Absolute copper mutual nH | 0.916 | 0.970 | **0.380** | 0.970 | 0.610 |
| Effective current density A/mm² | 46.52 | 9.30 | 9.15 | 40.99 | **7.06** |
| Board rise K | 8.590 | 8.170 | 8.110 | 8.358 | **8.012** |
| Sense magnitude mV | 0.555 | 0.537 | 0.966 | 0.537 | **0.005** |
| Drain to feedback panel fF | 0.462 | 0.505 | 0.495 | **0.416** | 3.857 |

Bold marks the smallest reported median. Use the uncertainty ranges
when comparing neighbors. The loss forecast cut loss about 83% relative
to the literal parent and 40% relative to the human layout. The sense
reading and via loss worsened against the parent. The human design kept
a much shorter magnetic loop. None of these values is the efficiency of
the converter. The board temperature rise uses a prescribed heat case.
A clamped capacitance cannot establish RF emissions or susceptibility.

## Independent comparison

The full grade used the same 0.30 and 0.20 mm supports across the five
layouts. All four automated choices survived the primary, exposure and
stress comparisons. The portable screen also retained all four.
The [direction audit](audit13.py) binds the PCB hashes to the strict
records for this circuit and seed. Check the base manifest and loads
separately. It compares the three changes against the original across
nine like quantities. Of 27 comparisons, 19 directions agreed, four
portable ranges overlapped a separated reference, four reference ranges
overlapped and none reversed. The reviewer abstained on all three drive
inductance directions. These are 27 dependent measurements of one board.
The audit uses the displayed intervals. It excludes total magnetic
pickup because the reference here uses partial copper mutual inductance.
It also excludes reference charge and arbitrarily normalized leakage
or emission ratings.

For a controlled repeat, supply the case directory holding the **full**
checks from the actual route and the source project alongside the PCB.

```sh
python offers13.py "$parent" "$case" new "$review" "$cad"
```

Run the [independent grader](grade-replay.md) on `new/same-rules` with
the unchanged control and the matching human reference. Run the
[portfolio comparison](../../../../plugins/haslam/skills/review-pcb/references/parallel.md)
on those copies with an explicit baseline, the same checks, loads,
0.5 mm pitch and the circuit entry in [sources13.json](sources13.json).
Then compare the saved results.

```sh
python audit13.py portable.json judgments.json directions.json
```

The same automated edit request on the separate repaired Humidity pilot
had no editable loaded nets because of locks. Keep that hold in the
denominator. No copper was unlocked to manufacture a comparison.
