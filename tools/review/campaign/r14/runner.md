<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 routing registration

Frozen before opening any R14 author responses, 31 December 2026.
[run14.py](run14.py) SHA-256 with LF line endings
`336ad5fee5f7d569682455b1dbdf21570dc26a8e15edbc39d1a55f11c451bc35`.

## Paired opportunities

* Every enrolled case has three starts, 12721, 38867 and 58309.
  These are solver seeds. The service does not promise deterministic
  authorship. A shared first Astra 6.3 response belongs to each arm.
  A second fresh session sees only its own first proposal and feedback.
  The original is always retained. A missing or invalid response consumes
  its turn. Independent construction is still possible in the aided arms.
* The **literal** arm submits exactly the model's poses. It can revise
  once after native observations. Use `raw`, then `retry` in the run tree.
* The **R13 release** arm (`fit`, then `hybrid`) runs exit planning with
  limit three. Use the first ID from `exit_plan.route_order`, skipping
  the exact previously tried ID on revision. Preserve an author drawing
  even if the software cannot offer a checked pose. Every proposed pose
  still requires physical and native verification. The first-plan
  feedback includes its exit estimates and any supported local measurements.
* The **R14** arm (`capacity`, then `capacity2`) uses this same policy
  with limit five and `route_trials` enabled. Its revision brief can
  include the chosen route trial and one alternate suggestion from
  `exit_plan.advice`. The larger menu is an explicit treatment cost.
  Both aided arms can use the same optional reservation based on actual
  opens. No reference poses or independent solver outcomes are supplied.
* If an isolated planner fails to return JSON, retain the exception,
  timing, and original response. Do not attempt to stage an unverified
  report. Give the literal fallback its ordinary native attempt. This
  handler was exercised on the **prior** Flyup case before enrollment.
  It preserves a failure on the released R13 wheel with an empty
  candidate list. A native failure is never an invitation for a free retry.

## Common controls

Use [seed10](../r10/seed10.py), the [single-turn runner](../sessions.ps1),
[coach10](../r10/coach10.py) and the [native pilot](../r10/layout/pilot.py).
Reuse the R13 harness host with the same native CAD backend. Each arm gets
two opportunities. Native routing has 210 seconds of nominal budget,
two rounds and no finish. Use four workers and four router slots with
2 GiB Java heap each. Record actual slot waits, stops, errors, elapsed
and CPU time, failures and memory. These are equal-opportunity trials.
Each arm pays for its own planning overhead and shared stages.

The same R13 0.11.0 wheel at
`6198ec0ff96f0c027ace32a35ef898779304856ffbce36a1df6f34cfc4fc6cfd`
supplies post-routing checks at 0.5 mm pitch, reservation and measurements.
Only the planner and stager vary between the aided arms. Stage and
verify separately. When an earlier native pose, source, probe and policy
match, use the same actual physical file and receipt. The [R13 results](../r13/runner.md)
showed that rerouting identical input can otherwise mimic a placement
advantage. A reserved input is a separate route. Keep every attempted
layout and withhold claims until the independent referee reports.

A suitable workspace has a sealed `selection` directory with inputs
from [sources12](../r12/sources12.py). Use the same setup as the R13
study. Put r14 and r12 on PYTHONPATH as well. Prepare and collect each
batch once. The authorized session runner reads each batch's `queue`
directory separately with `-SingleTurn`. Store spools and CAD outputs
privately.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python run14.py prepare "$work" "$spool/common" common
# Execute isolated model sessions here, then collect their replies.
python run14.py collect "$work" "$spool/common" common
python run14.py run "$work" "$cad" "$r13" raw fit
python run14.py run "$work" "$cad" "$r13" capacity --current "$r14" --digest "$sha"
# Prepare and collect retry, hybrid and capacity2 as for common above.
python run14.py run "$work" "$cad" "$r13" retry hybrid capacity2 --current "$r14" --digest "$sha"
```

Independent batches can run as their necessary inputs become available.
An arm must not read a different arm's responses. Native receipt sharing
requires the exact same verified physical pose and the same routing policy.
The benchmark tracks eligible candidates separately from any claim about
which competing electrical or thermal tradeoffs are preferable.
