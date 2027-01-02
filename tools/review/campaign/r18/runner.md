<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R18 paired placement and routing

Reuse the [R17 protocol](../r17/runner.md) on four unseen circuits,
twice each at router seeds 25117 and 62057. Each start gets one fresh
Astra 6.3 blank-board call and one independent native-only revision
call. The router seed cannot fix the stochastic model completion.
Results from the two starts per board are related observations.

| Slot | Starting point | Operation |
| --- | --- | --- |
| raw | shared first drawing | literal Astra pose |
| fit | shared first drawing | R17, preserve legal author pose |
| capacity | shared first drawing | R18, preserve legal author pose |
| retry | shared fit | fresh literal Astra revision |
| hybrid | shared fit | R17 deterministic evolution |
| capacity2 | shared fit | R18 deterministic evolution |

The revision comparison starts from **fit for all three methods**.
The inherited slot label hybrid now denotes a deterministic operation.
Account for fit once per two-stage workflow. An unaided first pass
followed by a revision of a different fitted design is not a continuous
unaided workflow.

The model revision gets the original public brief, selected fitted
poses, common routed geometry and native diagnostics only. As in R17,
transport includes track centerlines, arcs, via spans and zone
outlines. No final fill polygons or referee grades are supplied.
Both deterministic revisions use the exact same saved pose and
board hash, with positive finite loss measurements for loaded rails.
R18 also gets finite positive effective current densities on those
rails. Missing measurements cannot silently become zeros. Keep absent
opportunities in the denominator. Each revision requests three rounds
of local evolution and can spend at most one whole-board route.
Only the nominated evolved ID is eligible. Where submitted, validate
the original saved parent, selected ID and generation offer list.

Both versions use the same thermal and transient declarations,
exit-capacity analysis, provisional route trials and five-option
limit. The R17 wheel handles post-route measurements for every arm.
The host supplies its normal native routing, plane handling and
refill. Each route gets two nominal rounds with a 210 second budget.
Identical native inputs from the same board and seed reuse the
canonical route and are charged to both conditions. Failed native
stages consume their slot. Independent strict gates and physics
comparisons are separate.

## Replay

Use [the previous environment](../r17/runner.md) with r18 first on
PYTHONPATH. Point work/selection at the sealed enrollment. Use the
private spool only with the [authorized session batch](../sessions.ps1),
-Workers 4 -SingleTurn. Keep raw prompts and responses private.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python -m unittest test_run18 test_run15
python run18.py prepare "$work" "$spool" common
# Run the isolated author on common/queue.
python run18.py collect "$work" "$spool" common
python run18.py run "$work" "$cad" "$base" raw fit capacity --current "$current" --digest "$digest"
python run18.py prepare "$work" "$spool" paired
# Run the isolated author on retry/queue.
python run18.py collect "$work" "$spool" retry
python run18.py run "$work" "$cad" "$base" retry hybrid capacity2 --current "$current" --digest "$digest"
python runstats18.py "$work" --out "$work/primary.json"
python runusage18.py "$work" "$digest"
python runmovement18.py "$work"
```

## Frozen inputs

* Stable enrollment `394cad2a579f9c27af504e894b5c2f6066b12c98031e5f0c9bdf78c3fcf8a062`
* R17 0.15.2 `f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1`
* R18 0.16.0 `8c3714b5a5dc2f9310218e060a5ad2142283f51430fce04e71d10c87bfd10d98`

The [shared draft manifest](run-drafts.json) records the original
project and measurement bindings. [Run receipts](run-primary.json),
[per-slot charges](run-usage.csv) and [movement audit](run-movement.csv)
cover all 48 opportunities. No stage timed out. There were 30 unique
native routes, 11 aliases and seven placement DRC refusals. The
maximum process-stage RSS was 532844 KiB. Do not infer aggregate
memory or independent field coverage from these figures.

| Slot | Local measurement | New routes | Local seconds | Author seconds | Input tokens | Cached | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| raw | 3/8 | 3 | 113.3 | 284.06 | 138718 | 61312 | 11783 |
| fit | 8/8 | 7 | 269.3 | shared | shared | shared | shared |
| capacity | 8/8 | 0 | 273.0 | shared | shared | shared | shared |
| retry | 6/8 | 6 | 306.2 | 182.39 | 165521 | 61312 | 7243 |
| hybrid | 8/8 | 8 | 450.1 | 0 | 0 | 0 | 0 |
| capacity2 | 8/8 | 6 | 548.2 | 0 | 0 | 0 | 0 |

All model calls returned valid poses. The 16 sessions consumed
323265 tokens including cached input once. Seconds are summed charges
across starts, including reuse in each arm. Concurrent work overlaps.
Placement refusals avoid downstream costs. The two assisted first
drawings matched exactly for every start. Preamp 62057 retained
the literal poses. Both planners also moved parts on two native-clean
drawings, citing extent or clearance on Codec 62057 and Lamps 25117.
These changes alone do not establish that a physical repair was needed.

Both literal Digit revisions failed placement DRC. Across 130 movable
part instances the literal reviser changed 85, counting rejected
requests. Each assisted reviser changed 13. R18 and R17 proposed 118
and 31 offers across generations, respectively, with summed planner
times of 70.2 and 24.4 seconds. All 32 loaded net instances had
effective current density. R18 recorded five selected offers driven
by feed, two by thermal interaction and one by victim exposure.
These are proposal labels, not proof of improvement. Digit 25117 and
Lamps 25117 had identical evolved inputs for both planners. The other
six pairs required separate routes.
