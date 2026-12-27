# M19n.22 parent visitation

Four completed production searches stopped after the incumbent's first
child. Each delivered an evaluated choice, but none ran a selection step
with two available parents. Two longer local histories supplied four
recorded multi-parent decisions. All four were reproduced from their
prefixes. In two, the field tournament selected p0 after the acquisition
policy nominated p1.

## Paired local proposal replay

The comparison used six saved search directories containing five distinct
incumbent board hashes. The two longer histories shared one incumbent.
Each fork used the same saved observations, archive, seed, and one call
to the production local router. The enabled arm used the production
acquisition policy. The control disabled only `allocation.choose`, leaving
`population.mutation`'s least-visited fallback and the field tournament in
place. The control is an ablation of the current code.

Each saved history was replayed from its first two members through its
last member. This yielded four forks at observed decisions and six extra
one-step continuations. A fork never learned from another fork's output.
The independent variable is the selection policy at this one decision.
The comparison cannot measure convergence of two diverging populations.

| Observation | Enabled | Control |
| --- | ---: | ---: |
| Calls to the production local router | 10 | 10 |
| Different nominees, counted once per history and tag | 10 | 8 |
| Different parents actually visited, same counting rule | 8 | 8 |
| Field tournament changes to nominee | 2 | 2 |
| Requests for exposure | 10 | 10 |
| Via descent returned | 7 | 5 |
| Return access returned | 2 | 3 |
| Loop-shaped copper returned | 1 | 2 |
| New board hash relative to its prefix | 10 | 10 |
| Passed fresh KiCad DRC, connectivity and specialist retention | 10 | 10 |

Eight pairs produced byte-identical boards. Both differences were extra
continuations on the same initial host. The enabled policy picked the
incumbent or p2 where the fallback picked p1. These data show a difference
in proposals, with no demonstrated advantage in delivered electrical
quality. Replaying a local edit does not rerun downstream finishing,
width, thermal or field certification. The runs used equal operator calls.
Wall time is affected by warm caches and execution order.

| Incumbent SHA-256 prefix | Seeds | Status | New proposals per arm |
| --- | --- | --- | ---: |
| `3a444a9c` | 2713 | Delivered | 1 |
| `a48f2df6` | 1 | Delivered | 1 |
| `6215a9e7` | 21 | Delivered | 1 |
| `b95703e6` | 2309 | Delivered | 1 |
| `dffbd97e` | 2713–2715 | Two progress histories | 6 |

The replay checks the original cached field receipt's checksum and board
hash. It uses the saved solver key, so it does not validate the current
solver against the old one. A field receipt was missing on four enabled
calls and three control calls. Each occurred on an odd turn with only one
field contender. Those calls could not change parent through a tournament.
The local router consumes no tournament hint on these odd turns. Historical
member metrics are held fixed throughout.

## Reproduce

From the engine root with the project's Python, KiCad and research paths
configured, supply one or more directories containing `progress.json`,
`in.kicad_pcb`, `incumbent/`, `p0/`, any later member directories and
the original field cache where available.

```sh
PYTHONPATH=haslam/src:tools/research/converter:tools/research/buck \
  python tools/research/converter/visitation22.py --proposals "$SEARCH" "$SECOND_SEARCH"
```

Omit `--proposals` for a read-only decision replay. Proposal mode copies
the parent and its offers into temporary directories and reruns the local
router and DRC. The JSON distinguishes recorded parents, nominations and
actual parent arguments passed into each probe. A failed proposal counts
as a visit. Only clean consecutive local histories are supported. Global
reroutes, recovery rows and missing intermediate member tags need separate
attempt records.

## Changes worth testing next

1. Persist an attempt record before generating each child and close it on
   success, rejection or duplicate. Store the requested goal, nominated
   parent, post-tournament parent, realized operator and output digest
   separately. Advance exploration from the attempt count. A failed
   local call currently leaves no child and may repeat the same decision.
2. In local mode offer the operators that can actually run. The allocator
   asked for exposure every time while the route records used `vias` or
   `reference`. Counting those records against requested goals defeats
   the operator history used to learn gains and repeats.
3. Reserve a genuinely distinct proposal when a field tournament would
   keep returning to the same parent. Compare this policy over independent
   full searches and retain the incumbent and the entire verified archive.
   Measure actual delivered frontiers before changing a default budget.

## Follow-up on the production path

Local-only production runs now ask for copper, return access or via moves.
The selection record distinguishes the nominee from the parent actually
visited. A fallback consumes the requested operator's turn and credits
the gains only to the actual operator. An unsuccessful round writes a
separate attempt receipt so it advances exploration without entering the
archive. Global routing keeps its screen objectives. The default round
count remains one, which cannot compare multiple parents.

Four-round rail replays used the same incumbent and seed. The new run
requested copper, return access, vias and return access. The via turn
fell back to copper. Both versions used the incumbent, p0, incumbent and
incumbent in that order. All three decisions after p0 replayed exactly
in each run. The field tournament lacked sensitive port pairs. Treat that
as missing coverage. Current assurance records also preserve the requested
focus, realized operator, proposal mode and fallback flag. The two runs
predated these assurance fields. Their operator evidence comes from the
search records and the newer arm's attempt receipts.

## Finished-board comparison

Both runs used seed 21 and the same rail incumbent (`6215a9e7`). Rail27
used the original operator policy and rail28 the local operator choices.
Each produced four children. All eight finished boards matched their
module retention and coupled converter evidence hashes. All passed the
mechanical check and recorded zero KiCad errors and open connections.

These are point estimates from the finished-board fitness records. The
DC and switching-node columns are separate loss estimates. The historical
`converter.battery_W` axis reports mean loss including source resistance
for 5, 25 and 50 mA loads with respective weights of 80%, 15% and 5%.
Adding 18.450 mW output gives the average input draw, 20.273 mW for p1.
The calculation excludes other host loads and external wiring. Figures
are rounded after comparison.

| Board | DC copper µW | Switching node µW | Junction °C | Host loop nH | Host loop mΩ | Battery loss µW | Converter loop nH |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Incumbent | 22.266 | 4.031 | 37.43 | 1.4373 | 4.5255 | 1825.799 | 2.1811 |
| Both p0 | 16.750 | 4.426 | 36.00 | 1.4375 | 4.3033 | 1823.630 | 2.0499 |
| Both p1 | 12.779 | 4.436 | 34.47 | 1.3044 | 3.8926 | 1822.688 | 1.9734 |
| Rail27 p2 | 15.405 | 4.427 | 35.90 | 1.2876 | 3.9160 | 1824.190 | 2.0238 |
| Rail27 p3 | 14.048 | 4.436 | 34.80 | 1.2623 | 3.8127 | 1823.745 | 2.0054 |
| Rail28 p2 | 19.732 | 4.426 | 36.62 | 1.5328 | 4.6652 | 1824.415 | 2.0973 |
| Rail28 p3 | 13.761 | 4.436 | 34.68 | 1.2206 | 3.7595 | 1823.782 | 2.0186 |

Independent pairwise minimization of all 17 recorded axes retained all
five members in both searches before finishing. After finishing, p0
dominated rail28 p2. The joint archive had six nondominated vectors out
of seven distinct vectors. The shield fallback on rail28 p2 raised
switching-node loss by 0.395 µW relative to its parent. Neither that
metric nor the loop estimates establish sensitive-port coupling.

The common p1 had the lowest estimated DC loss, battery draw and junction
temperature. Rail28 p3 had the lowest host loop resistance and inductance.
Relative to rail27 p3, finishing reversed the direction of three changes.
DC copper shifted from +0.695 to −0.287 µW, host loop inductance from
+0.0145 to −0.0417 nH and junction temperature from +0.205 to −0.118 K.
Estimated battery power still rose by 0.037 µW. Ripple and droop remained
constant across the population, so this case provided no feedback for
regulation objectives. Track realized gains again after finishing and
mark invariant axes as uninformative within the observed population.
This single paired search cannot establish a general policy advantage.

## Delivery and uncertainty

Both production runs recommended p1. Each retained all five candidates,
including rail28 p2. The delivery hashes matched the finished boards and
the assurance records in all ten cases. All ten were flagged unstable.
The point comparisons above therefore cannot justify archive pruning.

| p1 host estimate in both runs | 0.32 mm | 0.24 mm | 0.18 mm | 0.14 mm | 0.14 mm shifted |
| --- | ---: | ---: | ---: | ---: | ---: |
| DC copper µW | 10.976 | 10.906 | 10.177 | 10.025 | 10.395 |
| Loop nH | 1.1995 | 1.1092 | 1.1827 | 1.1566 | 1.1096 |

Reconstructing the empirical envelopes before the diagonal half-cell
shift explains the flags. The unshifted DC and inductance holdouts
passed. The shift moved AC copper and track heat outside their envelopes
for all ten entries. Rail drop escaped for five children and overshoot
for both incumbents. For p1, the two finest track heat estimates were
equal, so that two-sample envelope had zero width. The shifted AC copper
estimate moved from 0.431 to 0.448 µW. Preserve the observed spread on
these axes when judging convergence. Converter mesh convergence remained
unchecked in these runs. Their unchanged battery scores across host grid
levels do not provide independent confirmation.
