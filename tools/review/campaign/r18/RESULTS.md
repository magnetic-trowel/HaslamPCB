<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R18 results

Keep R17's revision and combined copper available for low loss and low
drive inductance. Run the R18 search as a complementary branch for
sensitive circuits and current constrictions. Retain the shared draft.
There was no consistent placement win over R17 or unaided Astra 6.3.

## Trial and ablation

See [enrollment](ENROLLMENT.md), [changes](README.md), [costs](runner.md)
and [copper](COPPER.md). Each of four new circuit graphs had two starts.
A single blank-layout author response per start was routed literally or
through each assisted planner. Independent native, connectivity, physical
and numerical checks admitted 2/8 literal, 8/8 R17 and 8/8 R18. Both
assisted first layouts were identical on every pair. The second stage
shared the same routed draft. A fresh literal model revision passed 6/8
and each deterministic revision passed 8/8. Failures are yield outcomes
and never physics losses.

With just one revision, R18 had lower DC loss on one start and higher
on four versus R17. Three overlapped. Against six eligible Astra retries
it had lower loss once, higher four times and conflicting methods once.
R18 improved receiver capacitance and absolute mutual inductance on
four starts apiece against R17, worsening each on two. Estimated growth
predicted the loss direction twice and reversed three times against the
draft. The two-mesh magnetic hints confirmed three, left three unresolved
and withheld ten of sixteen checks. Keep heuristics for generating offers.

## Opportunity with copper

Count of R18 lower / higher / unresolved, where unresolved covers overlap
and inconsistent methods. Compare the best opportunity separately for
each axis. Both software menus include the draft, revision and two edits.
The literal and published controls have one option each. This is an
unequal search budget and cannot establish the quality of a single choice.

| Measure | R17 (8) | Astra retry (6) | Published as saved (6) |
| --- | --- | --- | --- |
| Copper loss | 2 / 2 / 4 | 6 / 0 / 0 | 6 / 0 / 0 |
| Maximum drop | 0 / 3 / 5 | 6 / 0 / 0 | 6 / 0 / 0 |
| Current concentration | 3 / 1 / 4 | 6 / 0 / 0 | 6 / 0 / 0 |
| Drive inductance | 0 / 4 / 4 | 5 / 1 / 0 | 6 / 0 / 0 |
| Absolute mutual | 1 / 2 / 5 | 4 / 1 / 1 | 6 / 0 / 0 |
| Sense magnitude | 2 / 1 / 5 | 5 / 1 / 0 | 6 / 0 / 0 |
| Board rise | 1 / 0 / 7 | 4 / 0 / 2 | 6 / 0 / 0 |

The six published pairs represent three originals, including conditional
as-saved Preamp. The Codec original remains on a mechanical hold.
The published Preamp led both seeds on shared resistance and receiver
capacitance. Astra led three times on exterior capacitance. No axis
measures radiated emissions, stability or thermal limits directly.

## Actual queue

Before independent grading, freeze the choices from the joint menu
including both generations. Four first inspections were available.
Three other queues withheld judgment and one reader failed. All four
first choices lowered loss, maximum drop and crowding against the draft.
They split 2–2 on sense magnitude. Against three eligible retries they
lowered loss three times but lost twice on absolute mutual with one
overlap. Only two first choices had eligible human comparisons.
Of 40 separated within-menu leaders on 14 probes per answered case,
37 appeared in the first inspection or its shortlist and all 40 remained
available. This is conditional single-axis coverage, not proof of Pareto
preservation. Held decisions are recorded in selection.csv.

## Release boundary

0.16.0 was frozen for the trial. Vectorizing geometry in 0.16.1 reproduced
all 16 plans and reduced summed revision planning CPU from 105.2 to
98.4 seconds on an alternating replay. 0.16.2 clarified withdrawal of
coarse leaders on fine holds. 0.16.3 fixed signed scalar readback.
Isolated offline replay of the eight pairs and eight menus recovered
Preamp 62057 (R17 balanced) and left all three holds intact. These
replays do not revise the prospective scores. The updated suite passed
1,068 tests and 13 subtests. Skill zip SHA-256
`df22a9a645663afa7bc14c3234f90cb3815513723de0d4d6cce592cb50637dac`.

Next test the same copper operators on literal model revisions with
matched opportunity counts. Compare the unedited draft, each revision
and both copper choices inside the same solver run. Track abstentions
and how often a cheap estimate would remove a verified specialist.
Use new graphs, including higher-current and multilayer designs.
