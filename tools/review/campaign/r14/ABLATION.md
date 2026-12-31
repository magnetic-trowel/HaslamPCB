<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R14 placement ablations

Additional trials, selected before running the alternate placements. Use
the same 24 board/start pairs, same first-answer model, shared native
pilot, route settings, checks, ordering and time per route as in the
[primary trial](runner.md). Do not feed measurements or the published
hardware layout to any of these arms.

| Arm | Input | Selection | Matched contrast |
| --- | --- | --- | --- |
| instruct | One fresh answer with compact skill instructions | literal | raw |
| both | Same instructed answer | R14 assisted | capacity, instruct |
| autonomous | No posed answer | R14 assisted | capacity |
| alternate | Original common author, no revision | next distinct R14 option | capacity2 |

The alternate is an alternative *second* trial to the author's
revision. Count the original first trial in each two-shot portfolio.
This removes the second session and its feedback, and also omits the
optional open-specific reservation. It is not a pure estimate of model
quality. If an instructed session is unparseable, keep that literal slot
missing and label a software fallback in the assisted analysis. Report
the cost of all 24 instructed prompts including failures.

Run ablate14.py on each arm, using one working directory and the
instructed jobs under `--notes`. Then run ablate_submit.py on the
primary runner and the parent of that directory (`supp`). That command
registers per-board complete nominations including four matched controls
with their original sidecars. Include only referee-verified common
support for each comparison. Prioritize independent native checks across
all circuits, then field comparisons on Gain, Lights, Scan, Sockets,
Clip, Register, Rails and Chime. The primary and common draft tests keep
priority. Report unavailable cases and do not update the main outcome
from these extra choices.
