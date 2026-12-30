<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R13 paired routing procedure

## Inputs and opportunities

[Enrollment](ENROLLMENT.md) describes the neutral inputs. Use
the [R12 sealing check](../r12/sources12.py) for these files and the
same Linux environment as [route12](../r12/route12.py). The four pairs
of seeds 32417 and 65519 give eight starts, with no guarantee of model
determinism. Every slot gets one placement and at most one native attempt
on that exact source with that seed, 210 seconds of native routing
budget, two rounds, no finish pass, and a 0.5 mm local review pitch.
This controls opportunity counts. Total elapsed time, native slot waits,
available JVM time and model tokens can differ.

[seed10](../r10/seed10.py) prepared a common brief from each blank.
[sessions.ps1](../sessions.ps1) used single-turn Astra 6.3 with no
tools. All eight first drawings were parseable. These first replies
were shared. The R12 second arm also used one [role
answer](../r12/roles12.py) per circuit. All four role replies parsed.
Charge those sessions once to the full R12 procedure. Common prompt
digest file SHA-256 was
`75ad77fe9f08f1014fdd9489e519c4500d3d79fc34cc74f15f626285d2665b52`.

| Arm | First opportunity | Second opportunity |
|---|---|---|
| Literal Astra | raw requested poses | retry with native diagnostics |
| R12 | fit, original fitter at limit one | hybrid from original, revision and construction with roles |
| R13 | capacity, exit plan suggestion at limit three | capacity2, revised drawing with capacity guidance and original if parsing fails |
| Separate ablation | independent, exit plan software alternative | none |

Keep the first proposal available. An independent trial costs its own
opportunity. Do not give it free credit in the single-route comparison.
If a physically identical peer is reused by the R12 pilot the stage cost
is still charged. The separate [control replay](runcontrol13.py) uses
the literal response only when the exit plan could offer no alternative,
before any routing begins. It charges the failed planning time as well.
Do not add this replay's successes to the frozen capacity arm.

[runrev13](runrev13.py) supplies each second author the same kind of
brief as the first one with its own prior proposal and diagnostics. R12
and R13 receive any available local measured feedback. R13 additionally
receives its projected exit conflicts. Both can try an optional escape
when the previous route identified an open. R12 uses the earlier
competition workflow. The frozen R13 first build did not integrate
capacity ordering into that competition. R13 operates directly on the
revised drawing. The comparison thus measures the complete policies.
No author receives a full-solver result or human layout.

## Frozen builds

The original R12 campaign and this control have different distributions.
The control here is the latest R12 release at R13 enrollment. Two R13
builds share a version string. Keep artifact hashes and tests separate.

| Wheel | SHA-256 |
|---|---|
| R12 release 0.10.15 | `ed6c186a02a965deef53ef08cb28c119c058b3abed586ac4ce500defcd644254` |
| R13 first 0.11.0 | `bd2b81ab60ea8d3beb0890fe9bd9c38b0e53b01b8ee5c35b97ead71b3edc151e` |
| R13 artwork diagnostic 0.11.0 | `8d30e9b6515a7e9ab4a88fd1282d5e621d4948b3bbf0db7777c7fedbc334db5f` |

In the initial simultaneous pilot, the default 6 GiB JVM limit on a
15 GiB host permitted only one router JVM at a time. Some starts waited
over 100 seconds and received just five seconds of Java work. Retain the
pilot as a sensitivity study. Rerun all first placements from the same
replies with a 2 GiB heap cap, three slots and three workers. The host
was shared, including with the tail of the pilot. Check remaining waits
individually. The pilot peaked below 750 MiB per recorded stage.
After the first runs completed, interleave all three revision policies
across four workers and four slots with the same heap limit.
Never select the better outcome between these runs.
The later support for fixed artwork arose from investigating an R13
refusal and belongs only in the diagnostic results.

## Running from receipts

Use an absolute workspace path with `selection`, `common` and `roles`
from the scripts above. Set the campaign, r9, r9/corpus, r10, r10/layout,
r12 and HaslamPCB source paths in PYTHONPATH. Set the native CAD and
router environment as in R12. Use distinct isolated wheel interpreters.
The spool directories below must be fresh. Send public briefs only with
authorization. Preserve both the digest files and the responses.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=3
python run13.py "$work" "$cad" "$old" raw fit
python run13.py "$work" "$cad" "$current" capacity independent
python runrev13.py prepare "$work" "$spool/retry" raw
python runrev13.py prepare "$work" "$spool/coach" fit
python runrev13.py prepare "$work" "$spool/revise" capacity
# For each spool run sessions.ps1 -SingleTurn -Workers 4 -Folder <queue>.
for stage in retry coach revise; do
  python ../r10/seed10.py "$work/$stage" "$spool/$stage"
done
export HASLAM_FR_SLOTS=4
python runrev13.py run "$work" "$cad" "$old" "$current" retry hybrid capacity2 --workers 4
python runstats13.py "$work" --out receipts.json
python runcontrol13.py "$work" control.json
```

[runstats13](runstats13.py) checks saved input and output digests and
the requested R13 decision against the actual chosen ID. Local measured
status is provisional. Apply the separate physical, refill, open and
native gates before evaluating any physical comparison.

[The routing summaries](runstats13.py) group identical PCB input bytes
within one matched start and charge the shared stages to repeated
poses. The sensitivity order is literal, fit, capacity, independent
and then literal, hybrid and capacity revisions. A byte-identical input
that was routed separately with a different number of opens is direct
evidence of routing variability. Do not attribute it to placement.

## Independent copper offers

This separate diagnostic uses the original flyup-32417 raw,
humidity-32417 first fit after pilot closure, and touch-65519 raw
retry. They were selected after checking connectivity. There is no
generalization claim for the conditional subset. Use the [R12 copper
workflow](../r12/copper/README.md). Build a parents file containing
these saved PCBs with matching sidecars and enrolled input directories.
Run its check, input, origin export and CAD passes. Use the plain
reviewer only. In that directory run the following command with `WORK`
set to the batch directory after applying the first edit.

```sh
python -c 'from pathlib import Path; from compare12 import send_second; import os; send_second(Path(os.environ["WORK"]).resolve(),"plain")'
```

The second isolated Astra session sees the original and earlier
submission with ordinary native observations. Run the plain export
and CAD passes. Keep both submitted boards, holds and errors. Neither
session saw the deterministic proposal, field grades or other authors.
Use [runoffers13](runoffers13.py) to check and aggregate the receipts.

The native CAD fidelity hold on the second Flyup edit was reproduced
with [runownership13](runownership13.py) using disposable copies.
An unchanged refill and the widths-only edit preserved the rectangle.
The second of the three requested vias alone reassigned it to GND.
Each of the other two via-only cases preserved it. Both the added
geometry and the complete request reproduced the change. The via
at (148.75, 79.92) mm has a 0.30 mm radius. Its center is 0.23 mm
from a 0.20 mm stroke centerline, a 0.17 mm geometric overlap.
The native writer kept the shape and UUID but changed electrical
ownership. The isolated edits are diagnostic probes only. No manually
repaired layout enters the comparison.

## Cost ledger

All 36 placement and role sessions returned usable replies. The table
counts each session once. The eight initial drawings are shared between
the three placement policies, including the same two seeds per board.
The six edit requests are separate follow-ups on successful routes.

| Session group | Calls | Input incl. cache | Cached subset | Generated | Summed seconds |
|---|---:|---:|---:|---:|---:|
| First placement | 8 | 188,158 | 48,128 | 14,005 | 338.42 |
| Literal revision | 8 | 192,668 | 62,976 | 7,304 | 219.61 |
| R12 roles | 4 | 57,660 | 35,968 | 1,227 | 51.81 |
| R12 revision | 8 | 193,958 | 64,000 | 8,731 | 240.49 |
| R13 revision | 8 | 194,664 | 58,752 | 9,283 | 251.90 |
| Routed editor | 6 | 167,643 | 33,408 | 2,220 | 82.04 |
| All | 42 | 994,751 | 303,232 | 42,770 | 1,184.27 |

Thus 1,037,521 gross tokens including 303,232 cached input tokens.
Including the shared drawing but excluding the separate editor trials,
the literal arm consumed 402,135 tokens, R12 consumed 463,739 with roles
and R13 consumed 406,110. Count router and CAD work separately. Summed
seconds cannot be interpreted as elapsed wall time across parallel jobs.
Model server memory is unknown.

* [Pilot receipts](run-pilot.json) record the default single router slot.
  The twelve listed model replies are reused in the matched study and
  should not be charged twice.
* [Control branch decisions](run-fallback.json) spend the same first slot
  on the original when the fit holds. Both Flyup starts would reuse
  their literal attempts. Native acceptance alone cannot qualify a board.
* [Flyup and Humidity](run-offers.json) and [Touch](run-touch-offers.json)
  record the two blind edit stages per input. Both Humidity replies
  retained the drawing. The original Flyup proposal violated two hole
  clearances. The revision cleared those errors. Both changed fixed
  artwork ownership and failed fidelity. See the [ablations](run-ownership.json).
  Both Touch edits passed native checks and fidelity, subject to the
  independent review.

## Matched native outcomes

[All 56 opportunities](run-matched.json) include eight separate
independent construction trials. The following counts are pre-referee.
Each column lists **remaining opens** after the native run. P means
native placement errors prevented routing. H means the frozen wheel
withheld the placement before routing. A zero can still have a changed
protected object, a blocked connector, a thermal hold or another issue.
Use the independent checks to qualify any physical comparison.

| Start | Raw | Retry | Fit | Hybrid | Capacity | Capacity 2 | Independent |
|---|---:|---:|---:|---:|---:|---:|---:|
| flyup 32417 | 0 | P | H | H | H | H | H |
| flyup 65519 | 0 | P | H | H | H | H | H |
| humidity 32417 | P | 3 | 4 | 5 | 1 | 6 | 4 |
| humidity 65519 | P | 5 | 2 | 4 | 3 | 0 | 6 |
| serial 32417 | 0 | 0 | 0 | 0 | 8 | 2 | 8 |
| serial 65519 | P | 10 | 4 | 14 | 1 | 17 | 2 |
| touch 32417 | 1 | P | 1 | 5 | 1 | 1 | 4 |
| touch 65519 | P | 0 | 1 | 5 | 1 | 0 | 8 |

All eight literal placements preserved the model's poses. Fit preserved
the exact drawing on serial 32417 and touch 32417 and reused both
native route receipts. Capacity and fit used the same physical poses
in five of six cases with a placement. Four of those five were also
byte-identical router inputs. The number of opens differed on three of
the four. Charging capacity the first identical route would change
its numbers of opens on humidity 32417, humidity 65519 and serial
65519 to 4, 2 and 4. No new route would qualify. On serial 32417
the estimate selected an automatic alternative with less projected
conflict, but that proposal left eight opens while the original had
none. The ablation reused this same automatic route. The R13 revision
on humidity 65519 reserved two nets and closed. On touch 65519 the
R13 revision used the exact revised drawing, declined a reservation
and closed. Each comparison combines the consequences of placement,
routing, and local trial choices.

| Two opportunities | Routes charged | Local serial seconds, sum | Median per start | CPU seconds charged | Largest stage MiB | Router time stops |
|---|---:|---:|---:|---:|---:|---:|
| Raw + retry | 9 | 1747.8 | 200.3 | 2351.1 | 600.6 | 3 |
| Fit + hybrid | 12 | 3011.0 | 466.0 | 3843.9 | 696.5 | 9 |
| Capacity + capacity 2 | 12 | 2581.3 | 413.1 | 3497.9 | 596.0 | 7 |

These totals exclude model time, role preparation and independent
grading. No outer pilot stage timed out. The router's internal stop
counts refer to the Java phase only. A stopped search can still
produce valid copper after further routing and repair. The matched
pilot charged 39 routes, with 36 distinct executions across all
arms and the separate ablation. Fit accounts for 415.1 shared elapsed
seconds and 580.1 shared CPU seconds. Peak memory measures one stage,
not aggregate memory. Matched maximum slot waits were 41.1 s in fit
and 18.0 s in capacity. Every retry arm had zero recorded queue time.

## Fixed artwork follow-up

[Diagnostic receipts](run-diagnostic.json) reuse the two frozen Flyup
drawings. No further author time was consumed. Both later placement
attempts cleared the native gates and local measurement. On 32417 the
requested poses and the final PCB digest matched the literal control.
There was no separate automatic candidate. On 65519 the selected
placement was automatic and the independent ablation reused it.
The original anonymous B.Cu shape stayed anonymous in both submissions.
The literal 65519 trial had retained the rectangle's geometry but
reassigned its net to GND. Compare the diagnostic separately from
the original eight starts and use the independent grade to determine
whether these designs are eligible.

To replay this sensitivity, copy the selection bindings and first
response receipts into an isolated workspace filtered to the two
Flyup starts. Run the capacity and independent steps with the diagnostic
wheel and two workers. Reuse the original sealed input directories.
The nominal native time settings and 2 GiB heap remain unchanged.
