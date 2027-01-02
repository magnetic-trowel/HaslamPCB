<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 offline package

Use the [skill](../../../../plugins/haslam/skills/review-pcb/SKILL.md) or
[wheel and examples](../../README.md) with Python 3.11 or later, NumPy,
SciPy 1.12+ and Shapely 2.1+ already installed. The package includes the
review code. Numerical libraries, model access, the host router, CAD tools,
the reference solver and benchmark projects are separate. Analysis of a
saved board works without KiCad, an account or a network connection.
Use an independent native checker to establish connectivity, refill and
DRC before accepting the result.

### Try a saved reply

For a demonstration, unpack `readback-examples-0.12.8.zip` next to the
skill. [Two sample reports](EXAMPLES.md) show a trade between loss and
pickup and an explicit refusal. [The example builder](readback14.py)
checks the original outputs and exercises all three commands in a clean
directory with the standalone interpreter and no installed packages.
This optional archive is 7,399 bytes with SHA-256
`5dec397b59e42728def408f1c104e1cd2af0f41483bedffce14c57d326a6b078`.
It contains numerical readbacks and instructions only.

## What to request

* **A first usable route.** Let the author provide functional groups,
  protected parts, service pins, drive and return paths. Try
  `"route_trials":true` and `"limit":5` in the layout request. Keep a
  feasible control. Retry an actual failure using the attempted pose ID,
  offending nets and observed obstructions. Check mechanical constraints
  even when native DRC reports zero errors.
* **A choice among layouts.** Ask for a second physical arrangement
  even if the first passed. Retain distinct routes. Compare matching
  loads and switching scenarios across all candidates. Look at loop
  inductance, mutual transfer, sense error and pickup separately from
  copper loss and thermal risk. Unverified candidates cannot win by
  failing to return a measurement.
* **A routed design.** Ask for the author's own edit before showing
  local alternatives. Reference the original by digest. Allow individual
  changes to be accepted or rejected. Refill and check each saved copy
  and remeasure the full portfolio. A local subset of an author's edit
  and an extension of it are separate proposals.
* **A large multilayer design.** If the direct thermal solve exhausts
  its mesh budget use `--pitch auto --refine` with `"solver":"layered"`
  in the heat declaration. Inspect the trial-specific grids, residuals,
  input power, electrical variation and thermal range. Where the contact
  distribution is uncertain, `"pin_sharing":"area_and_equal"` adds a second
  deposition hypothesis. Supplied pad fractions remain fixed.

The [heat guide](../../../../plugins/haslam/skills/review-pcb/references/heat.md)
describes scope and memory. Each case needs credible loads, mechanical
constraints, component watts entering the PCB and cooling. Convergence
of the linear equations does not establish the accuracy of these inputs.

## Package fingerprints

Use **0.12.8** for new work. Run the identity preflight first. Save
the charged comparison and inspect a short reply or one named option
without solving again. Each rail's voltage drop and loss, including the
return, can move against the total. Review the assumed material and
reported thermal coverage in the same response. Even when an option
has no unique minimum, check its changes under `also_retained`.
Use `polarity_changed` to identify sign reversals by the displayed units.

```sh
haslam-review --portfolio menu.json --preflight --charge sources.json
haslam-review --portfolio menu.json --tradeoffs --charge sources.json --refine > saved.json
haslam-review --report saved.json --handoff
haslam-review --report saved.json --variant ID
```

Stop after a failed preflight. Replace `ID` with an exact label in the
saved report. Both saved-report reads also work with the skill's Python
archive and the standard library alone. The full solver still needs
the dependencies above. Do not stage an old proposal under a different
version. Recompute after changes to the inputs or the numerical tool.

| Current build 0.12.8 | Bytes | SHA-256 |
| --- | ---: | --- |
| review-pcb skill | 890252 | `3391e6d048703f1973a08b4a3eb00abb8439903e0f2aebb573f120ad78536ee3` |
| Wheel plus examples | 931006 | `d6e29f3280f75d3c991bef88d0213228301d3c42dfe35cb78eb929d777653817` |
| Wheel | 807465 | `e666667d647b641ed0213f2f06c3368fbc823581817260e54033e2148b153082` |

The 0.12.8 executable has SHA-256
`4ac0342eb6dc8e3fe949a9caf24d5df64c1c1bbca03a8b9208cf17e466beaea8`.
This build adds a contour-preserving third thermal mesh retry and
a residual correction to the layered solver. The original operator
and guards remain active. See the [paired heat test](REVIEW-HEAT.md).
1,040 review tests and 13 subtests passed. The installed wheel and
unpacked skill passed the isolated smoke checks. The short numerical
examples are the same 0.12.7 saved reports, independently read back
with 0.12.8 without site packages. Their responses match exactly.
This release changes no fresh authoring or primary referee evidence.

| Saved-choice experiment 0.12.7 | Bytes | SHA-256 |
| --- | ---: | --- |
| review-pcb skill | 889391 | `a044b04c80bb5813fef14db1eb966eba33440307495640a47663a2515aef9ba9` |
| Wheel plus examples | 930211 | `3d0a256639399e3101d8d9b8a1f0c164fdea8e13c477ca843ac305c69fcc2c9b` |
| Wheel | 806890 | `90437d31c1cab8af4d64bf2d837228008d2487336e8d8b4f4cf13d7eef5f8661` |

The extracted script has SHA-256
`d86418d0dfddb75212a0aea7d69faeb0c9362315a6c608f0992390046184c43c`.
The 1,031 review tests and 13 subtests passed, including the
[retained alternatives tests](../../../../haslam/tests/test_review_r14brief.py).
Both installed wheel and archive passed installation smoke checks with
network and subprocess calls blocked. A separate test runs the packed
reader with `python -I -S`. This caught a launcher dependency check on
`--variant` and prompted a correction before distribution.

The [saved-menu study](SAVED-MENUS.md) keeps original circuit inferences,
hold status and matched timing distinct from this readback iteration.
Caught allocation failures now return a resource hold and exit code 1.
A killed or interrupted process cannot promise any reply.

## Earlier client

Version **0.12.5** introduced the lock check. Compare the project, components, rules and
locks with `haslam-review --portfolio FILE --preflight` before spending
time on numerical analysis. The command works with both a common blank
and routed controls. A missing lock and a moved anchor are separate
problems. This check cannot clear a DRC, fill, connectivity or electrical
hold. See [the check on the enrolled drawings](CONTEXT.md).

| Prior build 0.12.5 | Bytes | SHA-256 |
| --- | ---: | --- |
| review-pcb skill | 884391 | `61ad4d23a1f8bfd3c6b705d7b1063ee2514815f7569502163f075e2c42783a27` |
| Wheel plus examples | 924655 | `52dd81cf6f3a28e7dea31dfa63a8e29c99595b19469a2670a7b8a214b69cba2a` |
| Wheel | 802657 | `bb45773e9ccdc6c8abe85d014f970d0f24c141a1aa7aae454f482be41dc1c078` |

The extracted script has SHA-256
`a279fb7bf29179a51e8b0070a55b5596ad30e51c64c111b2c3ec6f48ce0bf90d`.
All 1,019 source tests and four subtests passed. Six targeted
[regressions](../../../../haslam/tests/test_review_r14context.py) cover
context checks, enforcement of existing protections and charge requests.
The archive passed isolated installation and offline handoffs. The wheel
and bundled CLI both passed the portable workflow tests. The 0.12.4
paired study remains a measurement of its own frozen client.

Version 0.12.3 could stop with an index
error or attach a charge warning to the wrong drawing if a different
physical check withheld part of a portfolio. The current client binds
each conductor mesh directly to its drawing. It still retains every
alternative for review when a model refuses to rank. All four new
[regression cases](../../../../haslam/tests/test_review_r14charge_identity.py)
failed before the fix and passed afterwards.

| Paired build 0.12.4 | Bytes | SHA-256 |
| --- | ---: | --- |
| review-pcb skill | 882929 | `3cd1f20e3f47863fd9adbb0317b07bb03992a073ea6ce7c599d0c456e2e01a15` |
| Wheel plus examples | 923167 | `7daf1c005bbc077da4c908d8d65d7f23ad2e83d153770f381e297e0ca3ed9faf` |
| Wheel | 801540 | `c2e34cff754d42b09c34f15f00339823c6bbe10adc019bce48f4a09c2f092536` |

The extracted 0.12.4 script has SHA-256
`cf52965e39ee59bfb6709ba8a8813bca0cb2a42b101322fd36d7327f05b277f0`.
The source suite passed 1,013 tests plus four subtests. The offline
wheel, isolated skill, metadata, archive integrity and rule table
checks passed. The [blank portfolio replay](BLANK-REVIEW.md) and
[paired editor replay](PAIRED-REVIEW.md) exercise this exact script.

| Earlier measured build 0.12.3 | Bytes | SHA-256 |
| --- | ---: | --- |
| review-pcb skill | 882828 | `f582fca07d98b5892261d5a45af47bb2937369f293fb9ab51a2720cfc913bfb6` |
| Wheel plus examples | 923069 | `ffa26c6d6d4f8cabff3af7fa8763c4581143200c7ac92b7ea38cf2fc7a028ad3` |
| Wheel | 801450 | `e5d6426b495692a78b950d9ec08ddfe1adb5050c8661a6ed29b04833ce08e9df` |

These identify the actual archives tested. An operator-spacing edit in
the layered solver and its tests after packaging leaves their parsed
Python syntax trees identical but can change source-based digests. Use
the artifact digest when reproducing the CLI experiment. A fresh build
may have a different digest.

The frozen author/layout study used the specific R14 placement wheel
in [run-results.md](run-results.md) against the [released R13 wheel](../r13/RELEASE.md).
The primary experiment is separate from later replays. The portable
temperature, charge and magnetic experiments identify their own versions.
Model responses were never regenerated to suit a subsequent reviewer.

## Checks

The 0.12.3 source test pass ran 1,009 tests plus four subtests. Skill validation,
zip integrity, rule table checks, an isolated extracted skill run and
installation in a new offline virtual environment passed. The isolated
runner used Python 3.12, NumPy 2.5.5, SciPy 1.18.1 and Shapely 2.2.0.
See [replay14.py](replay14.py) for the deterministic placement and menu
comparison and [layered14.py](layered14.py) for the paired package test.
The archive does not ship developer paths, run spools or model responses.

The layered method uses an additive common-temperature projection
with multiplicative correction on both sides of symmetric layer sweeps.
Each sheet solve stores the unit lower factor, positive diagonal and
permutation. The update uses conjugate gradients on the original matrix,
including optional conductive lead connections. Signed heat transfers
are evaluated by the same solver. Shape, symmetry, pivot, energy, residual
and passivity checks can still reject a solve. The node and factor storage
limits are resource safeguards, not estimates of a product limit.

On the published Chime board, a 0.25 mm request and its half step
overran the original electrical GND limit and produced the same unaccepted
mesh. Automatic pitches of 1.307878 and 0.653939 mm yielded four distinct,
growing electrical mesh pairs. At those pitches the direct thermal mesh
still exceeded capacity. The layered command retained the full geometry
with 213,660 and 265,924 unknown temperatures. It took 19 iterations
at each pitch. Predicted board rise was 8.75823 and 8.84467 K for
470 mW of device heat plus loaded copper loss. An isolated run took
81.63 s with 633,500 KiB peak RSS. GND loss changed from 48.20 to
53.35 µW across those two grids. The temperature agreement alone
cannot qualify the electrical field. This is a numerical control.
The human Chime layout remains ineligible for the primary mechanical
comparison. No temperature here is a measured junction temperature.

For a sensitivity run apply [electrical_ladder14.py](electrical_ladder14.py)
to a sealed board with the installed wheel. The quarter-octave ladder
retains repeated samples, distinct samples and failed requests separately.
The supplementary checks do not promote a held full-solver decision.

The independent thermal comparison also tested all eight published
boards. The seven within the direct mesh capacity had identical
electrical losses and thermal mesh fingerprints at both levels. The
maximum difference in peak rise was 1.253e−8 K. On the four-layer
Chime mesh, the separate equal-power-per-numbered-pin hypothesis
gave 9.114–9.236 K instead of 8.758–8.845 K with area weighting.
Changing how heat enters the board matters more than linear solver
roundoff. These predictions describe a load case, not hardware data.

On Chime the consecutive ground losses at 0.654, 0.550 and 0.462 mm
were 53.350, 53.426 and 55.940 µW. The last change was 4.7% after only
0.14% on the previous step. Further attempts at 0.389 and 0.327 mm
exhausted the allowable ground mesh. Do not treat small changes on
one pair as an accuracy guarantee.
