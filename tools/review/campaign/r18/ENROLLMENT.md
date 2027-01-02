<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R18 independent panel

Two paired starts (25117 and 62057) per board. Size classes refer
to movable packages. These four two-layer circuits were selected to
exercise both short simple branches and sensitive analog inputs. The
panel cannot estimate population yield.

| Fixture | Original board SHA prefix | License | Fixed | Free | Terminals | Probe |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Lamps | e84dafa5 | MIT | 1 | 4 | 14 | Two indicator branches sharing a supply and return |
| Digit | e52c6db3 | MIT | 6 | 10 | 41 | Seven-segment display drive and transistor control |
| Codec | f5104ace | MIT | 2 | 18 | 99 | Headphone supply and differential microphone pickup |
| Preamp | d41500bd | CC0-1.0 | 4 | 33 | Filtered supply and output current with high-impedance input pickup |

R10 acquisition tools and earlier inventory screening had inspected
the CAD files. We verified all pin groups, pinned graphs and topology
against 159 earlier identities through R17 and within this panel. The
tests establish graph novelty relative to that history. Pretraining
overlap is unknown. Before author sessions, we rejected an encoder
with a DNP switch and a radio with a connector footprint overlapping
populated packages in the 2D model. These were fixture checks. They
did not use generated placements or edits.

The [current paths](terminals18.json) and [charge probes](sources18.json)
are imposed operating scenarios. Each current path and loop closes at
real pins. Lamps exercises two branches. Digit holds the display
position and energizes one segment and its sink transistor base.
Codec monitors one differential input while the output section draws
from the supply, and applies a separate logic regulator load. Preamp
holds the potentiometers and probes the output transistor current and
a high impedance input. Circuit behavior, emissions spectra, transistor
operation, stability and absolute temperatures are outside this assay.

## Original controls

The four originals passed native DRC and opens both saved and refilled,
with stable installed layers. Lamps and Digit had unchanged fills.
Preamp and Codec had changed fills, so the physical reference is the
original saved copper. **Codec human stays on mechanical hold.** The
body approximation for C14 and R2 overlaps by 0.00005592 mm² before
and after refill. The electrical results for this example are diagnostic.
No tolerance or eligibility change was made. All four supported the
full two-pitch finite-volume, PEEC, thermal and charge probe suite
during human preflight. The preflight PEEC pair was 0.20 and 0.175 mm
for Codec, 0.30 and 0.20 mm for the other boards. Subsequent matched
cohorts use the referee's unchanged support search.

## Reproduction and evidence boundary

Use the [R15 environment](../r15/ENROLLMENT.md) and R10 library tools.
The local authorized source commits in table order are

- `79638d58b11b0f55457f26083628073508c4d25c`
- `08bbb27392c9968e1a81da192d738b8ea7757783`
- `ab4f69628c61db65872682ac0a984652cb393ef6`
- `7a88ad9753e761863cf717b74b17cea04af85cfa`

Use ports10 with terminals18, then sources12 and cumulative R9 through
R17 history. Run `python enroll18.py STABLE NEW_CHECK HISTORY_DIRS...`.
The approved enrollment is `fresh/stable` SHA-256
`394cad2a579f9c27af504e894b5c2f6066b12c98031e5f0c9bdf78c3fcf8a062`.
The [isolated referee](../r14/grade.md) uses fieldplan file SHA-256
`352d855ff43be4309f858dd33e69c999cd9982fb4820f01dfd914b1f927b055a`
and signed packet header
`66319ce1799c1c32d215c9fe9f226432cb3521a236f626b9394ac44b295e08bc`.
Keep the enrollment and independent referee environments separate.

- `python grade18.py primary WORK EXPORT --digest R18_WHEEL_SHA256`
  validates all six scheduled slots per seed. Unsubmitted drawings
  remain in the attempt count. Call `inventory` with the same two
  directories after all boards finish.
- `python grade_copper.py WORK EXPORT BOARD REGISTRATION_SHA256`
  binds the shared fit draft, hybrid and capacity2 evolved parents,
  and two potential copper edits for each. Each manifest uses the
  exact original project rules. Matching labels may share one exact
  field calculation. Aliases are not independent wins.
- `python grade_join.py WORK JOIN_CSV AGGREGATE_COPPER_SHA256`
  compares original packet identities, finite-volume pitches, PEEC
  pitches and common intervals for overlapping labels.
- `python grade_pool.py WORK EXPORT BOARD` regrades the exact union
  if the primary and edit supports differ. These supplemental
  `independent-pooled-*` assays include each available retry. Use
  them for cross-study comparisons only. They cannot increase the
  number of successful layouts.

Run `python grade_coverage.py WORK EXPORT COVERAGE_CSV` to verify
published receipts and report coverage. Human rows describe original
as-saved references, including the mechanical hold. Other rows count
strictly eligible generated layouts. Multiple roles and seeds may
map to one physical input. One field job is a geometry evaluated at
one pitch. Worker peak RSS and CPU describe newly measured field
jobs within that cohort, excluding reused packets. Stage times include
replay overhead and may overlap across studies. These figures are
independent verifier costs, separate from layout-generation time and
token usage. Small energy and current residuals check conservation
only. They do not establish physical accuracy or convergence.

## Matched support and coverage

The paired studies below share 32 labels including human references.
All 32 matched exactly in board identity, FV grids, PEEC grids,
common intervals and electric probes. No pooled run was needed.

| Circuit | PEEC pitch pair, mm | Strict primary labels | Strict edit-study labels |
| --- | --- | ---: | ---: |
| Lamps | 0.30, 0.20 | 11 | 14 |
| Digit | 0.20, 0.25 | 8 | 14 |
| Codec | 0.175, 0.15 | 10 | 14 |
| Preamp | 0.30, 0.20 | 11 | 14 |

The primary denominator is 48 scheduled slots. Seven had no submitted
drawing. One saved Codec layout from the literal author at seed 62057
failed the 2D body check for C8 and C9 (0.1596 mm²). All 40 strict
primary labels, representing 29 distinct artifacts, and all 56 edit
study labels had complete paired core measurements. The edit count
includes the fit and evolving parents and exact aliases. Do not sum
the labels across studies as independent designs.

Across human controls, primary cohorts and edit cohorts the referee
recorded 172 measured pitch jobs, 51 verified replays and zero other
field outcomes. Maximum worker RSS in measured field jobs was 666396
KiB. The largest absolute reported KCL and energy residuals were
2.15e-12 and 1.31e-12 or less, respectively.
