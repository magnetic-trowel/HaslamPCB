<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# R16 author and routing protocol

Repeat [the R15 protocol](../r15/runner.md) on four fresh circuits
at router seeds 23017 and 58757. Two are simple, two complex. The
two seeds share a schematic and board constraints, but each has a
fresh first model call. The service does not guarantee deterministic
authorship. Preserve all eight starts and every scheduled opportunity.
The sealed enrollment SHA-256 is
`0129828742493926a986c75cec7f79c98c49fbb13b7cc081187be915aa710113`.
The runner SHA-256 (LF) is
`6bbf51929942074b9d408776bf90252e83be9dc5e0518f946aed8b420ccce68c`.

* `raw` and `retry` are literal Astra 6.3 poses plus native observations.
* `fit` and `hybrid` use the frozen R15 package 0.13.0, SHA-256
  `5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0`.
* `capacity` and `capacity2` use the R16 package 0.14.0, SHA-256
  `36fdf790f4b22897113c6eeef02b87cc4c4446fbb11513206070911595b953fd`.
* `alternate` is a separate software-only second opportunity. Use the
  same R16 first layout, followed by the specific proposal in the
  original advice, without another model call.

[run16.py](run16.py) reuses the [paired harness](../r15/run15.py).
The R15 package supplies common post-route measurements. Use the same
native policy and two nominal routing rounds with a 210 second budget
for every opportunity. The layout request uses exit capacity, route
trials and five choices in both aided arms. The host retains the common
first attempt even after a failed revision. Never promote a failed
attempt or a leftover file lacking a bound receipt.

Before prompting, require the paired driving and receiver terminals
and the same component heat sources supplied by the independent
enrollment. The blank board supplies zone outlines. The accompanying
checks supply loads, heat, transient and sensing information. Both aided
arms send their entire original advice when available as well as native
and local evidence. A fresh revision sees only its own arm. No sealed
grade, published pose or other author's alternatives are in this packet.

Before sending R16 feedback, save hashes of the first report, selected
option, layout request, checks, loads, start, receipt and actual revision
context per case in original-offers.json. Bind to board and seed even
when IDs coincide across starts. Recheck the same hashes on collection,
revision and before and after the alternate. Reuse the
[original alternative stager](../r15/runalternate15.py). No re-planning
or rank-based reconstruction of the advised file is allowed. Keep model
requests, proposed IDs, physical staging and downstream board identity
separate. Literal request equality is stricter than geometric equality,
for example angles separated by one full turn.

## Reproduction

Use the linked predecessor's offline CAD and wheel environments,
adding r16 before r15 on PYTHONPATH. Set work/selection to the sealed
enrollment. Python scripts below use the R16 directory. Authenticate
the authorized [model batch runner](../sessions.ps1) separately.
Keep prompt and response spools private.

```sh
export HASLAM_FR_XMX=2g HASLAM_FR_SLOTS=4
python -m unittest test_run16 test_run15
python run16.py prepare "$work" "$spool/common" common
# Run sessions.ps1 -Folder <common>/queue -SingleTurn -Workers 4
python run16.py collect "$work" "$spool/common" common
python run16.py run "$work" "$cad" "$base" raw fit
python run16.py run "$work" "$cad" "$base" capacity --current "$current" --digest "$digest"
for k in retry hybrid capacity2; do
    python run16.py prepare "$work" "$spool/$k" "$k" --digest "$digest"
    # Run sessions.ps1 on this batch as for common.
    python run16.py collect "$work" "$spool/$k" "$k" --digest "$digest"
done
python run16.py run "$work" "$cad" "$base" retry hybrid capacity2 --current "$current" --digest "$digest"
python ../r15/runstats15.py "$work" --out "$work/primary.json"
python runusage16.py "$work" "$digest"
python runadoption16.py "$work"
python run16.py alternate "$work" "$cad" "$base" --current "$current" --digest "$digest"
```

The unaided and R15 feedback sessions can begin before R16 planning
finishes since each uses only its own source. All three revisions
must be ready before native revision trials. Give the independent
grader only the scheduled receipts and resulting native files. The
supplemental arm has separate manifests and charges.

## Cost and attribution before independent grading

All 32 distinct Astra turns returned usable JSON. The service reported
658,376 input tokens (233,088 cached), 37,028 output tokens and 961.98
summed seconds. The [trial receipts](run-primary.json) and [charged
usage](run-usage.csv) distinguish execution from attribution. Each arm
pays for the common response plus its own revision. Local elapsed times
include shared stages. Peak RSS is for the largest individual stage, not
the concurrent worker pool.

| Arm | Input | Cached | Output | Model s | Local s | Local CPU s | Peak KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Literal | 310995 | 107648 | 18384 | 455.58 | 1499.31 | 1589.94 | 650752 |
| R15 | 326506 | 97152 | 20975 | 509.20 | 2127.32 | 2370.30 | 581284 |
| R16 | 328507 | 120960 | 21795 | 557.23 | 2055.50 | 2260.23 | 847456 |

Of 48 primary opportunities, six literal proposals stopped at placement
DRC. There were 32 independent routes and ten physically shared slots.
One inner router stopped explicitly on time. No outer stage timed out.
The R15 and R16 Mixer 58757 revisions both had one open. The rest of
the routed opportunities reached measurement. Independent eligibility
still requires the mechanical, physical and native gates.

R15 and R16 produced identical first placements on six starts. Only
Sampler differed at both seeds. Each aided arm retained four of eight
initial drawings and two of eight revision drawings without movement.
All eight R16 revision contexts contained the same nested advice and two
grid samples as their [sealed original reports](run-offers.json).

### What authors did with the examples

We retrospectively compared each revised pose to the **shown** examples
in the original advice. [Adoption data](run-adoption.csv) records whether
the distance to the suggested anchor decreased, separately from the
shortest absolute angular difference. A dimension already at the target
was excluded for that reference. There is no tolerance for calling a
partial movement an exact match. R15 authors moved 17 of 21 anchors
closer, R16 authors seven of 17. After fitting these counts were 17
and six. One R15 and zero R16 examples were copied exactly by the model.
Across 142 movable references per arm, authors changed 127 R15 and
128 R16 poses. The fitter then changed 33 and 38 poses, respectively.
The proposals and prompts varied, the authors were stochastic and the
trials did not randomize individual hints. This comparison cannot
attribute a change to the wording or determine whether an example
improved a board.

### Automatic second opportunity

Every [automatic alternate](run-alternate.csv) differed in verified
placement from its corresponding R16 revision. The Sampler 58757
alternate reused the matched R15 first route. Seven ran independently.
All six non-Mixer alternates reached measurement. Mixer had four opens
at 23017 and two at 58757 despite zero native rule errors. Charging
all eight gives 1089.10 summed local seconds, 1337.57 CPU seconds and
592884 KiB peak stage RSS. This excludes the first R16 planning and
route already charged in the shared first opportunity. No further model
turn was requested.
