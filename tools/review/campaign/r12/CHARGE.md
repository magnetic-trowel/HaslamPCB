<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Electric pickup without a waveform

A clean revision can consume less copper power but push more charge into
a gate. When a designer cannot supply real edges, the cheapest useful
question may be about source and victim identity. The [standalone
test](../../../../plugins/haslam/skills/review-pcb/references/charge.md)
uses no model call or assumed switching waveform.

## Additional test specified after the primary decisions

On 30 December at 11:15 UTC, fix the screen for this diagnostic at
wheel SHA-256 `d98e1692542f005028636a5c14ca4a3483d10be2bfe45987275ea7b25f14a417`.
The treatment has no access to the independent electric columns.
The frozen decision list contains 126 scheduled comparisons. Its
SHA-256 is `4babd7ddd6d9f0ba243348743794de717d7a7360cd2967da70d28c56e38ddb69`.
Use [the placement sources](sources.json) and [the independent drawing
sources](pencil_sources.json) with the exact same source, reference and
victim roles. The latch, relay and servo boards informed development,
including an inspection of their independent outcomes. Report them
separately in this test. Native outcomes and nominations are already
known throughout the campaign. This extension cannot establish an
unseen end-to-end advantage for a new policy.

1. Compare the two actual submissions for placement (R12 versus
   unaided), direct drawing (assisted versus native), and each editor
   against its own common parent. Require two different, eligible
   artifacts. Preserve counts of holds, empty submissions and unchanged
   copper. Do not select by either model's scores.
2. Check the exact project files and independent receipts. Issue a
   local refill assertion only from a qualifying, rerun native check
   with stable filled copper. Run the installed wheel on the saved
   pair. Use one thread, common registered cells, two pitches, and
   a translated fine lattice. Include the installed application costs
   separately from examiner work.
3. Match against both independent field representations using the
   preregistered primary supports first. A topology-only common ladder
   for nominees is a separate diagnostic. Use the additional whole-panel
   common ladder separately to include eligible inputs that no editor
   ultimately selected. A missing probe remains missing at each support. For source, victim, reference
   and exterior charge, require sign agreement and strict separation
   of sampled intervals. Count overlaps, unavailable polarities,
   invalidities, grid reversals and absent supports. Include actual
   errors where both methods give a value. A thermal hold alone does
   not disable the independent charge measurement. Keep it a hold
   for the whole-board decision.
4. Never infer lower EMI, receiver voltage or leakage current solely
   from a change in charge. Retain both clean choices on a tradeoff.

The panel kernel also has an analytic test. For two equal-area Gaussian
patches in vacuum, the potential matrix has equal diagonals and a
closed-form axial interaction. The reference uses the scaled complementary
error function. The far branch of the portable kernel keeps only the
second moment. In the 2 mm separation test the source estimate was
0.02208303 pF against 0.02208330 pF analytically. A provisional one-part-
per-million criterion failed. The regression now checks the direction
and the calculable fourth-moment bound of the truncation for all three
quantities, plus agreement with the intended approximate inverse. This
bounds the kernel step on that test, not the error on arbitrary PCBs.

## Follow-up after numerical review, 11:32 UTC

Repeat the diagnostic without changing any inputs using wheel SHA-256
`7040dbdd52579016ed356fb813f3679e2ba22bde9da6fac9434b1b0564a98829`.
A constructed case in the independent review translated a small driving
pad, a receiving pad and a ground pad 95.5 mm on a homogeneous slab.
In 0.10.8 an extra ground tile on each copy counted as refinement and
the victim intervals could separate by about 9%. This cannot reflect a
physical change in the model. Version 0.10.9 requires actual refinement
of every named net per copy, with one bounded geometry-based retry.
All three intervals on the translation problem now overlap. A distant
unresolvable electrode withholds the comparison. The replay is a
sensitivity test of the same post hoc sample.

### What changed on the same drawings?

The two ledgers contain 48 eligible changed pairs, 45 after collapsing
repeated artifact pairs. The other scheduled decisions include 43
identical layouts, 20 without both copies and 15 held. The three
development cases still count as development. Compare the actual fields
separately from this software sensitivity check.

| One-volt check | Jobs without holds | Median elapsed | CPU sum | Wall | Peak RSS |
|---|---:|---:|---:|---:|---:|
| 0.10.8 | 41/45 | 8.74 s | 475 s | 515 s | 229 MiB |
| 0.10.9 | 42/45 | 10.10 s | 514 s | 551 s | 229 MiB |

On 37 of 45 jobs at least one range changed. Across 72 requested
receiver observations 40 stayed separated in the same direction. Eight
shifted from separated to overlap, one from higher to unavailable,
three from overlap to lower and two from unavailable to lower. None
reversed from lower to higher or vice versa. Four remained unavailable,
three went from overlap to unavailable and eleven still overlapped.
Clamping is a modeling choice. These are receiver observations clustered
within board pairs and do not represent 72 independent wins.

Two chassis starts and one converter start exceeded the revised dense
panel budget. Four earlier holds concerned sign failures. A change in
sign availability is a reason to inspect both samplings. No earlier
hold has been reclassified. The wall timings include simultaneous
independent grading and folder setup. RSS is the maximum of individual
job measurements.

```sh
python charge_delta12.py "$work/chargeQ" "$work/chargeS" change.json
```

The repeat plan SHA-256 is
`96eb3d4946b95c8bf8074c38d8af75f89284f8ff3e98b5e1ba82147a6457b54d`.
The checker verifies the pair list, inputs, script, saved tests, digest
binding and identity of successful runs.
