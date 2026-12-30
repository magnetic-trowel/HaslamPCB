# A last step that improves LLM-made boards (2026-12-29)

Scope: one more agent, with a written task, on a two-layer board an LLM has already laid out and revised: what it gains against plain further passes of equal cost, how it was tested, what failed. Not here: code that places and routes from intent -> [layout-kit-2612](layout-kit-2612.md).
Keys: last step, layout last step, open points list, fresh agent review, plain pass control, equal-cost control, blind pair review, sealed boards, stale zone fill, single measured fault, ask tool

Status: live line on branch `skill/layout-kit`. Consistent gain in building and using the board; no proven electrical gain. Reviewers, solvers and test designer are the same kind of LLM. No board was built or measured.

## Result

Sealed test: boards the text had never met, text frozen before. Both arms start from the same board (first layout and four plain passes). Then one last step, or plain passes by fresh agents until they had used at least as many tokens. Three blind reviewers per board; each names a winner overall, and a winner if only "fails" and "may misbehave" counted.

| Test | Boards | Overall, step : plain | Electrical only, step : plain : tie |
|---|---|---|---|
| version 8 | motor driver, thermocouple converter, sensor puck, fan controller | 10 : 2 | 4 : 4 : 4 |
| version 10 | GaN half bridge, echo receiver, -180 V bias supply, I/Q receiver | 11 : 1 | 5 : 4 : 3 |
| both | 8 | 21 : 3 | 9 : 8 : 7 |

- The electrical lead of version 10 rests on the echo receiver (3 : 0), whose circuit is doubtful. Without it: 8 : 1 overall, 2 : 4 : 3 electrical.
- Tokens after the split, step / plain, thousands: version 10: 208/275, 274/282, 161/212, 168/234; version 8: 241/285, 147/236, 153/248, 209/316.
- Lists of 8 to 12 electrical quantities per board, written before the layouts were compared: version 10: 39 of 43 equal within error, 3 better for the step, 1 for the plain passes. All within their limits.
- What wins: true names at every connector pin on both sides, warnings where a wrong connection destroys something, pin 1 and polarity marks, thermal reliefs, clear screw heads.
- What it did electrically where it won: on the echo receiver it led three SPI lines round the board edge instead of through the analog path. Stray capacitance to that path fell from 276 to 1.5 fF (measured after the review). Size of the fault: 0.6 mV at the converter input against a step of 2 mV.

## Why it works

1. A fresh agent. The one who made the board does not see its faults.
2. The weak points its predecessors named, handed on as a list; each must be cured, shown harmless with a number, or explained. Plain passes name the same weak point again and again and leave it.
3. Finishing for the people who build and use the board, checked by a script that lists every word with its nearest pad and net.
4. Plain passes run dry: on the fan controller two in a row changed nothing.

## Dead ends

- Calculation as a step of its own (`STEP-E`): 5 : 7 against one plain pass. It won where an error was over its limit (heat into the puck's sensor) and lost where it moved a switching cell for a few kelvin in a model. With a strict bar (`STEP-E2`) it left 4 of 4 boards unchanged for about 100 000 tokens each. Now part of the fresh look.
- Version 9, a script as judge of the print and a priority order for words: 4 : 8 against version 8. It leaves words out.
- One measured fault as an agent's only job: each of the three was handled correctly, but the way is costly. Current sense of a motor driver: 3.9 to 6.0 mV down to 0.8 to 1.0 mV by the agent's definition of the error, over two hours. Battery sense of a mist maker: 2.9 to 0.05 mV, a fault only against a very strict limit. The third was an artefact of the tool, and the board was left alone. Check the definition of the error first.
- Against the untouched first layout everything wins: a plain second pass beats it 9 : 1. Such a comparison proves nothing about a tool.
- Published human layouts are no useful bar either: they lost 24 : 0.

## Traps

- A file can be saved with stale copper areas. One board of 26 had a ground pad open as saved and connected after a refill; a check that refills first hides it. Check both ways (`check/check.py`).
- The coupling question of `ask.py` has wide error bands, 0 to 41 mV in one case. Only a value that clears its limit by more than the band is a fault.
- Two hints in version 10 came from boards used for its comparison with version 8 (8 : 4 overall, 6 : 0 : 6 electrical). Only the sealed test counts.

## Open

- An electrical gain. Plain passes cure most of what can be cured afterwards; the first layout is the place left to look, at equal total cost. Two attempts failed there: planning from scratch, and the better of two first layouts.
- Files: [tools/research/layout-kit/last-step](../../tools/research/layout-kit/last-step/README.md).
