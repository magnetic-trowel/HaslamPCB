<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->

# A schematic-level test of switching loop recovery

**Both workflows recovered a plausible directed loop on all six matched converters and both tuning pilots.** The offline tool also supplied a plausible path on each. The main observable difference was which operating information the assistant explicitly requested before estimating losses.

This is a retrospective diagnostic on eight previously released schematics. No reserved board was used. It measures recognition under an explicit reporting format. It cannot establish that the skill improves a completed layout, that a particular capacitor carries most of the pulse current, or that an electrical target has been met.

## Paired results

Each arm had one isolated model turn per schematic. The baseline saw component references, values, pin numbers, functions and net membership. Both arms shared the requested answer fields and direction convention. The assisted version also saw excerpts from the review skill and the offline program’s tentative path, parallel options and contact ambiguity. The program uses pad spacing when ordering candidates. Neither arm received the evaluator’s stored path or operating data.

| Cohort and method | Plausible ordered drive | Exact stored drive | Consistent roles, contacts and alternatives |
| --- | ---: | ---: | ---: |
| Six matched, unaided | 6/6 | 6/6 | 6/6 |
| Six matched, assisted | 6/6 | 4/6 | 6/6 |
| Two pilots, unaided | 2/2 | 2/2 | 2/2 |
| Two pilots, assisted | 2/2 | 2/2 | 2/2 |

All eight assisted replies used the same ordered drive as the program. The raw tool proposed the stored capacitor on six schematics. On the other two it proposed another output capacitor connected across the same pair of nets. Both workflows named the other candidates. Shorter pad distance alone cannot establish how high-frequency current divides between capacitors. Device, mounting and interconnect impedance all matter.

Both arms distinguished the specified power contact and listed the other controller pins sharing the driven net on all three relevant boards. The examples included feedback, exposed and thermal contacts. Both arms requested clarification of the contradictory inductor unit on the one affected board. No unsupported numerical operating point or current split was found in the masked reading. One model rater assessed the text with arm labels hidden. Prompt style and phrasing could still reveal the treatment.

## Exploratory reading of requests for missing data

After seeing the replies we counted explicit terms in their lists of unknowns. This is a wording diagnostic outside the predeclared score. A general request for a waveform may include several of these quantities implicitly. The assisted prompt lists these quantities, so their appearance does not establish understanding, independent discovery or better engineering decisions.

| Explicitly named information | Matched unaided | Matched assisted | Pilots unaided | Pilots assisted |
| --- | ---: | ---: | ---: | ---: |
| Switching frequency | 6/6 | 6/6 | 2/2 | 2/2 |
| Duty | 0/6 | 6/6 | 0/2 | 2/2 |
| Current step | 0/6 | 6/6 | 0/2 | 2/2 |
| Voltage swing | 0/6 | 6/6 | 0/2 | 2/2 |
| Edge timing | 2/6 | 6/6 | 2/2 | 2/2 |
| Hard switching | 0/6 | 5/6 | 0/2 | 2/2 |

A useful workflow is to expose the candidate bank, highlight ambiguous contacts and ask once for the missing electrical conditions. Leave parallel current distribution unresolved until there is part and layout evidence. A single candidate hint can anchor a selection, particularly on boards with more than one viable capacitor.

## Costs and coverage

| Both cohorts combined | Unaided | Assisted |
| --- | ---: | ---: |
| Calls with successful event replay | 8 | 8 |
| Input tokens | 97,461 | 100,998 |
| Cached input subset | 45,184 | 58,880 |
| Output tokens | 2,042 | 2,270 |
| Reported input plus output | 99,503 | 103,268 |
| Median model request duration | 14.96 s | 16.61 s |
| Summed model request durations | 119.80 s | 128.05 s |

The additional reported tokens were 3,765 across eight turns, about 3.8%. Cache use differed substantially. The counts include runner overhead and do not estimate cost in currency. Durations are per-request measurements rather than elapsed parallel campaign time. One common local netlist extraction per schematic took 0.833 s median including process startup. Both workflows used the same extracted schematic. The command used the campaign’s configured Astra alias. The returned events establish separate turns and token counts but do not attest to a specific model release.

## Reproduction

Run `python reproduce9.py` in this package to reproduce the tallies from the portable tables. Run `python -m unittest -v test_role9 test_role_flow9` for synthetic checks. The table, method and test files contain no service conversations, raw board files, instantiated role prompts or private answer inventory. The files give reproducible aggregation and software tests. Replaying the original service exchange requires the withheld materials.

The private audit used `python role_logs9.py FROZEN COMPLETED_QUEUE --receipt RECEIPT_HASH`. It cross-checks exact input digests, common schematic data, skill excerpt identity, separate single-turn event histories, final text and token counts. The public event file contains counts only. The raw-tool comparison and private qualitative observations can be checked against the corresponding private study files under the access rules of the original experiment. See [README.md](README.md) and [RUBRIC.md](RUBRIC.md) for preparation and grading.
