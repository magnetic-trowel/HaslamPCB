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

## Larger comparisons in 0.10.13

The three budget holds had not reached a physical solve. The revised
reader first attempts the original grids. If that geometry does not
fit and the caller asks for `--refine`, a second partition can use up
to 5,400 panels per solve. All copies get common registration. The
decision is made on geometry alone. Missing electrodes, failed
conditioning, sign conflicts and numerical errors do not trigger the
larger partition.

In development, doubling the original panel counts gave common grids
but a failed physical sign in two Chassis samples on the second seed.
Tripling the original budget allowed a finer common partition with no
sign failure there. The comparison on that seed remained unresolved.
Keep this sensitivity in mind when interpreting a near-zero calculated
charge. In the first synthetic block test an out-of-stack negative layer
coordinate produced a nonphysical image distance. I repeated it with
the two modeled surfaces at 0 and 1.6 mm. This fixture error did not
affect the generated boards.

The interaction matrix still includes every pair. Working in blocks of
384, the solver builds one triangle at a time and stores symmetric
entries. It keeps the lower triangle and the original diagonal to verify
the residual by symmetric matrix-vector products after an upper
Cholesky factorization. The code checks positive definiteness, reciprocal
condition and voltage residual. Regressions compare the blocked and
ordinary solutions on multiple electrode masks and reject singular,
indefinite, ill-conditioned and nonfinite matrices. A separate
randomized two-surface comparison at up to 1,473 panels gave a maximum
capacitance difference of 2.7e-15 pF and maximum potential residual
below 2e-14 V. These compare implementations of the same matrix.
They do not bound how well the matrix represents the board.

| Release | Measurements /45 | Median s | CPU s | Elapsed s | Peak MiB |
|---|---:|---:|---:|---:|---:|
| 0.10.9 | 42 | 10.10 | 514 | 551 | 229 |
| 0.10.13 | 45 | 11.10 | 647 | 684 | 359 |

All 42 prior comparisons were identical after removing only the release
tag. The extracted skill under an isolated interpreter with no tools on
PATH reproduced the three new installed results exactly, in 82.6, 65.3
and 52.5 seconds. The new maximum panel count in those runs was 5,281.
All eight previously missing receiver ranges are now present. Seven
overlap and one separates toward higher pickup. With only the eight
freehand matched pairs and the independent two-model electric check,
the reviewer separated four of nine independently higher receiver
probes. Five were unresolved by the reviewer. The independent reference
itself did not separate the other five probes. The reviewer gave a
lower indication on one of those. Treat unresolved effects as uncertain.
These are recalculations of inspected cases.

```sh
python charge12.py "$panel" "$env/bin/haslam-review" expanded
python charge_delta12.py previous expanded transitions.json
python parity12.py run previous "$panel" "$skill/scripts/haslam-review.pyz" "$python" packed
python parity12.py check previous expanded packed
```

* Plan SHA-256 `7712f5c680c9735e12842e6f44bfc6a9ff04bf6a6a7045129b714519de523bd1`
* Change report SHA-256 `cdb04bcaec77757572a19d0b4c15c4896d60dd1c45f66a2f1692bb66b9c24fd1`
* Archive check SHA-256 `637c69596bca36df097e12239f9f3737e7788ea5f8476678792a5be7251d14a3`
