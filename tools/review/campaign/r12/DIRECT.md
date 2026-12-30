<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Drawing a board from a blank

Seven fresh schematics, two starts each. Both arms received the same
first response and could draw all copper, including vias and polygons,
with three retries. The comparison is between ordinary native feedback
and the frozen R12 assistance. Each arm can use the full allowance.
The assisted arm pays for additional processing. See [protocol](PROTOCOL.md),
[native checks and costs](NATIVE.md), [case-level evidence](direct.csv),
[the observed frontier](front-direct.csv) and [axis leaders](front-direct.leaders.csv).

## Where assistance helped

The assisted arm submitted ten strict results against nine. Eight starts
passed on both sides. The two additional successes came from Thermometer,
the loss from Radio. The seven-circuit sign test has one gain, one loss
and five ties. In the six simple starts the comparison was 6 to 4.
In the four most complex it was 2 to 3. Neither consistency nor a
positive complexity effect follows.

The following is **every distinct eligible pair with matched electrical
evidence** on the `nominated` field grids. PEEC entries are medians under
the declared terminal tests. Loss is copper dissipation at those currents,
in microwatts. It excludes switching and other component losses. Each
pair must also pass the independent finite-volume check. The two seeds
for each board share the same circuit.

| Circuit | Seed | Free parts | Unaided µW | Assisted µW | Unaided nH | Assisted nH | Sense error | Receiver coupling |
|---|---:|---:|---:|---:|---:|---:|---|---|
| Converter | 8087 | 19 | 5.544 | 3.555 | 3.460 | 3.435 | Lower | Higher on both |
| Converter | 25229 | 19 | 3.004 | 2.495 | 5.287 | 4.711 | Higher | One higher, one unresolved |
| Feed | 8087 | 2 | 53.41 | 38.25 | 14.16 | 12.82 | Lower | Higher |
| Feed | 25229 | 2 | 39.36 | 34.17 | 16.22 | 15.86 | Higher | Unresolved |
| Photo | 8087 | 6 | 0.710 | 0.399 | 18.44 | 14.67 | Overlap | Higher |
| Photo | 25229 | 6 | 0.627 | 0.384 | 16.67 | 12.76 | Higher | Higher |

Independent loss, drop and RMS concentration intervals favored the
assisted copy on all six. Median PEEC changes were −32.1% for loss and
−26.1% for RMS concentration. Separate contact models gave median
loss changes from −33.2% to −32.7%. Peak current density fell on
three pairs and overlapped on the rest. Via loss and peak plated
density each fell three times and rose three times. Realized copper on
the two Feed starts used 22 vs 19 and 17 vs 22 vias. Via count alone
would not identify good routing.

Loop inductance fell on five pairs, overlapping on Converter 8087.
Loop area fell twice, rose twice and overlapped twice. Mutual magnitude
fell twice and overlapped four times. The separate finite-volume-only
sense probe favored unaided on four of six. Requiring all matching
field models leaves three higher assisted errors, two lower and one
overlap. Changing the support or evidence requirement can change the
answer.

## Where assistance hurt

Receiver capacitance increased on six of eight named probes, with the
other two unresolved. The exterior one-volt charge rose in five starts
and overlapped in one. Driven capacitance rose in three and overlapped
in three. The median coverage-model changes were +5.5% for receivers
and +23.7% for exterior charge. The two Photo starts used more copper.
The Feed and Converter copies had nearly the same total area as their
peers. Measuring which surfaces interact matters even when the count
and area barely change.

These are **exposure proxies**. The tests clamp conductors to fixed
potentials and use the same stack, test window and mesh for both
copies. They do not establish RF emissions, immunity, insulation
leakage or susceptibility with the actual receiver impedances.
No automatic choice follows from any one axis.

Two Photo pairs had primary thermal coverage. Both were tradeoffs.
The other four qualified pairs had electrical results without complete
primary heat. With an independent area-based heat calculation, three
pairs were cooler, three overlapped, and all six had tradeoffs.
The other eight scheduled starts had five holds, two missing finite-volume
comparisons on Chassis and one absent submission. The primary comparison
therefore provides **no complex-board physics win**.

## How the reference changes the answer

The qualified as-saved human comparison covers two starts each on Feed,
Converter and Thermometer. That set differs from the comparison with
unaided Astra. Six matched electrical tests favored assisted loss and
drop. The median PEEC loss difference was −84.4% under those specific
assumptions. Only the Feed original passed the strict repeatability gate
among these three. This comparison cannot rank the authors in general.

On matched `paired` supports only the two Thermometer starts had complete
primary evidence against the original. One favored the assisted layout
on the primary axes and the other had overlapping evidence. Those are
both comparisons to the same as-saved original. The alternative area
calculation had four primary-axis dominance outcomes and two conflicts
across the six starts, conditional on its different heat model. All
human effort and product-specific constraints remain unknown.

## Availability of alternatives

For a controlled sensitivity, hold eligibility fixed across the objective
sets and include all alternatives, with identical artifacts collapsed.
Only three starts on two circuits have multiple comparable points on
nominal supports. Of 15 points, 14 survive the nine primary families,
with one dominance pair, 24 conflicts and nine overlaps. Adding driven,
receiver and exterior capacitance retains all 15, with 31 conflicts and
three overlaps. The assisted menu includes ten of those 15 and the
unaided menu five. The two menu sizes differ because legal yield differs.
A menu containing an alternative does not establish that its user would
select it.

The all-candidate supports give four comparable starts on the same
number of circuits. One of 18 layouts is removed on primary objectives.
All 18 survive the extra electric objectives. The independent
implementation checks the primary frontier before any sensitivity
is tabulated.

## Reproduce

Use the [research environment and private registrations](COMPARE.md).
Columns describe the left arm relative to the right. The trial, measurement
support and all absences stay in the [direction file](direct.csv).
See [the shared-draft key](SHARED.md#reproduce-and-interpret).

```sh
pins="$work/direct/fixtures/pins.json"
python evidence12.py direct "$pins" direct.json "$panel/drawings/judgments.json"
python front12.py direct "$pins" front-direct "$panel/drawings/judgments.json"
python effects12.py direct "$pins" "$panel" "$heat" matched-direct drawings
python directions12.py matched-direct.json direct.csv
python plate12.py "$referee" drawings photo 25229 native hybrid photo.png --scope nominated
```

* Primary evidence SHA-256 `8372a97d02316ea1ad4394fcdf9b48a215d7525f99ec107683fb9fe7f1feac8f`
* Paired intervals CSV SHA-256 `08de6cdcfb451de5e75239acc4b0fc610704ec27e41fca5518645c883303e917`
* Paired summary SHA-256 `1b365f299dcdac7795af2fc338f3dcebd899f6b9217f8ecb55432b0b88036304`
* Observed frontiers SHA-256 `d155a5b53f5f6c73d5046c18232ce02b59d819f10373198d071d0dd46e128a49`

## Diagnostic contact extension on the larger board

The original finite-volume contact meshes failed for both Chassis
starts. The [independent extension](referee/SUPPLEMENTS.md) retains
those failures, applies the same additional supports to both submitted
layouts, and requires matched saved geometry. The two field pitches
are 0.30 and 0.20 mm. The alternate contact pitches are 0.219542 and
0.177 mm. These results never enter primary eligibility or selection.

| Chassis, 30 movable parts | Assisted loss mW | Unaided loss mW | Assisted board rise K | Unaided board rise K |
|---|---|---|---|---|
| 8087 | 0.655–0.658 | 0.775–0.776 | 12.874–13.272 | 12.883–13.302 |
| 25229 | 0.939–0.941 | 1.049–1.051 | 12.657–13.099 | 12.670–13.114 |

Loss ranges here span the supplemental finite-volume tests. The field
order agrees. Heat is the alternate area/split model. Repeating the
comparison on all fourteen scheduled starts yields eight lower
assisted loss, drop and RMS density results across **four circuits**,
five holds and one missing assisted ballot. Peak density fell on four
and overlapped on four. The alternate thermal model found three cooler
boards and five overlaps. These are the original six paired starts plus
two more, without resampling the author.

The Chassis loop-area and mutual results improve in 8087 and worsen
in 25229. In 8087 all three receiver couplings and exterior charge
increased. In 25229 all four electrical exposure ranges overlapped.
Across the eight matched starts this leaves nine increases in receiver
coupling and five overlaps, counting the fourteen separate probes.
There is no evidence of reduced receiver exposure against unaided Astra
in this set.

The original human Chassis layout passed the submitted electrical and
geometric checks. Its copper changed on native refill. It had higher
modeled loss at 8.341–8.455 mW but lower mutual magnitude at 0.922 nH
versus 3.348 and 3.316 nH assisted. Magnetic area was about 680 versus
783 and 807 mm². Its supplemental rise range of 12.548–12.679 K was
lower on the first comparison and overlapped the second. The original
steady model favors the human on both starts. They share one original.
The published design uses 219 vias, versus 29 and 25 on the assisted
copies. Geometry and conductive returns changed together. No causal
claim about via count follows.

Across the eight assisted-to-original matched starts in the supplemental
comparison, loss and drop were lower on all eight and the alternate
heat estimate was lower on six, higher on one and overlapping on one.
Five other starts had holds and one lacked a ballot. The comparison
uses the electrically intact as-saved human layouts, which have
different support from the unaided model panel.

```sh
python plate12.py "$referee" drawings chassis 8087 native hybrid chassis.png --scope nominated --contacts "$referee/drawings-contacts-native.json"
python plate12.py "$referee" drawings chassis 8087 human hybrid original.png --scope paired --contacts "$referee/drawings-contacts-human.json"
```

* Native contact diagnostic SHA-256 `384f1a889b4778b13040db199b84dfb85025ca93173aadf1de65e6d34a07bb36`
* Human contact diagnostic SHA-256 `a311cd081f3b338e20869de6d44cb3bfdcd45dfc7790e28518885f80937dd459`
