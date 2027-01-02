<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 follow-up feedback experiment

Registered after the first paired results and before additional responses.
This is a mechanism test on reused data, with no new holdout claim.
Only 16 of 24 starts had identical R13 and R14 initial physical inputs.
Include every such start regardless of success. Fourteen passed the
strict first gate, while Chime 12721 and Scan 38867 did not. This limits
the sensitivity of any cumulative yield estimate. Seven boards are represented.

## Parity and randomization

All 16 matched the initial selected ID and shared the same native outcome.
The two arms agree on the problem and all common observations after removing
only `estimated_route_trials` and `alternate_placement`. The two offered
reservations are byte-identical across arms. [runfeedback14.py](runfeedback14.py)
checks these facts and byte identity to the original prompts before submission.
No grades or reference poses enter the prompts. Prompt hashes and schedule
are safe to disclose. Store source files and model replies separately.

Allocate two fresh responses to each prompt on each start. Use
[sessions.ps1](../sessions.ps1) with four workers, single-turn mode and
the same signed-in Astra 6.3 configuration. Randomize case order and
worker assignment with seed 615821. In each group of four cases, each
worker handles one instance of each arm. Workers advance asynchronously.
Prompts use opaque handles. No session sees another reply. Repeats
estimate service variability, without assuming controlled sampling seeds.
All 64 sessions consume their opportunities even if a request fails.

## Native comparison

Process each response as the R14 second turn with the same R14 planner,
initial placement ID, optional reservation, native 210-second policy,
two rounds and no finish. Reuse and charge physically identical input
under the same policy. Never count the four fresh responses as four
chances for one method. Compare revision-only eligibility and opens
first, then rescue with the initial retained. Report agreement between
repeats of each prompt and cross-arm comparisons weighted equally by
case. Distinguish shared versus changed geometry and attributable costs.
The intervention combines extra route estimates and one suggestion.
It does not isolate those two effects. Reuse of boards, shared evidence
within a case, asynchronous workers, finite routing time and the absence
of deterministic model sampling limit generalization.

## Outcome of the repeat experiment

Both prompts gave 29 qualifying revisions in 32 calls. Neither
consistently rescued Scan 38867. The [direction test](feedback_fields14.py)
compares every hinted revision to both unhinted revisions, then
repeats with the shared first route available. Each row below covers
16 starts and 14 distinct quantities. The original 15th measurement
was the aggregate of a single receiver. [The dashboard](report14.py)
verifies the individual and sum records agree before collapsing them.

| What can be chosen | Consistently lower | Consistently higher | Both directions | Intermittent | No separation | Incomplete |
|---|---:|---:|---:|---:|---:|---:|
| Just the revision | 14 | 20 | 57 | 10 | 1 | 122 |
| First or revision | 7 | 15 | 34 | 23 | 36 | 109 |

Of 448 distinct probe decisions, 91 changed direction between repetitions.
The raw list including the repeated receiver had 101 such cases out of
480. Do not interpret these as independent board wins. They give little
support to adding more instructions alone. The [placement control](CONTRIBUTIONS.md)
holds model output fixed and measures what the fitter does with it.
