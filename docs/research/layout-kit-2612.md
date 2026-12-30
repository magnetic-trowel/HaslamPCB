# Layout kit for a frontier LLM (2026-12-28)

Scope: `haslam.layout` and the skill `layout-pcb`: which part of placing and routing a two-layer board the LLM does and which the code, the runs behind that split, what failed. Not here: reviewing a finished layout -> [physics-advisor](physics-advisor.md).
Keys: layout kit, layout-pcb skill, LLM layout, intent file, kit explore, kit finish, LLM versus code, blind drawing review, simulated harm, power copper from intent, layout lint

Status: live line on branch `skill/layout-kit`, started from `df51c35`. The split below lowers simulated harm but loses every blind review; the floorplan is to go back to the LLM (Known faults, 0). Interim numbers, one or two runs per cell. No board was built or measured. Since then a different approach, the LLM lays out and a fresh agent finishes, has done better: [layout-last-step-2612](layout-last-step-2612.md).

## The split

1. The LLM reads the circuit and writes an intent file: blocks, which capacitor serves which pin, precious nets, which chips have a clocked core. No coordinates.
2. `kit explore`: code places eight candidates, routes, checks with KiCad and simulates them (`arrange.py`, `maze.py`, `copper.py`, `explore.py`).
3. The LLM picks by the measured table and changes single things; `kit build --keep` redoes only the copper a change touches.
4. `kit finish`: full rebuild, variants of ground vias and supplies, best by simulation. `lint.py` names drawing faults after each build.

## Judges

- Harm: total of `haslam.excite.evaluate` at typical values; lower is better; differences under 20 % are noise.
- Drawing: blind reviewers compare shuffled pairs. The same pair twice gives the same answer 78 % of the time, so about 190 decided pairs separate 60:40 from 50:50.
- The two disagree: the board of lower harm won 10 of 25 decided pairs, the one with less copper on the back 17 of 25.
- Limit: the harm model also steers the kit; reviewers and solver are the same LLM.

## Harm, typical

| Board | unaided, two runs | LLM places by hand with the older kit | merged flow, played by its developer | merged flow, fresh solver |
|---|---|---|---|---|
| openvalve | 7.4 / 25.5 | 4.0 | 3.9 | |
| supercap | 2.2 / 6.0 | 1.1 | 2.0 | |
| blaustahl | 506 / 873 | 176 | 305 | |
| sodium | 48 / 722 | 3.3 | 81 | |
| lora | 1311 / 551 | 28 | 48 | 192 |
| ah3 | 10.1 / 17.8 | 3.6 | | 3.6 |
| qwiic | 17.5 / 13.9 | 11.3 | | 6.5 |

- All boards in the table are connected and free of DRC errors.
- Blind review: older kit 7 won, 6 lost, 1 tie against unaided. Merged flow (qwiic, ah3, lora, fresh solvers): 0 of 12 verdicts (six pairs, two reviewers each) against unaided, marks about 5.5 against 7.5.
- qwiic, fresh solver: copper loss 26 mW against 5 to 7 mW unaided.

## Who is good at what

| Task | LLM | Code |
|---|---|---|
| Circuit intent (roles, clocked chips, capacitor to pin) | 99 % right | 90 % |
| Ranking floorplans before routing | chance | crossings 0.43 rank correlation with the routed result; nothing predicts harm |
| Seeing 24 seeded faults in a finished board | 19 | 19; both miss turned capacitors |
| Sketching the way of the nets | worse than the router alone on 11 of 17 | router |
| Coordinates | misses mostly up to 0.05 mm | exact |
| Copper at converters | harm ×0.31 | ×0.45 (seven boards, same placements, against no power copper) |
| Meaning of labels, turning a chip, sensitivity of a net, the remedy | yes | no |

## What helped

- Dense ground vias, about 1 mm apart, around chips with bypass capacitors: harm ×0.81, better in 20 of 21 layouts. Over free area: almost nothing.
- Simulating every candidate: harm of candidates from one intent differs up to 190-fold.
- A fresh critic (circuit text, pictures, file): 22 of 24 points true, the fixed board preferred 8:0 on four boards; no control with equal extra builds. One remedy raised harm 29-fold: simulate every remedy.
- Crystal load capacitors flat at the chip's pins, ground pad towards its ground pin: 146 to 72 on lora (one run).

## Dead ends and weak results

- Route sketches by the LLM: dropped. LLM choosing among floorplans by eye: dropped.
- Cheap estimates as a filter for candidates: rank correlation 0.09 with the routed result, 0.03 with harm.
- Search around one floorplan: equals the hand-finished board on 2 of 6, 1.3 to 4 times worse on 4, copper loss 1.3 to 2.5 times higher on 5 of 6, 170 to 810 CPU minutes. It exploits whatever has no price.
- Power copper from intent: copper loss ×0.68, harm ×1.02 without sodium; sodium swings by near-cancellation. Useful as a simulated variant, not as a fixed step.
- Power paths laid before the signals, pours under chips, wider supplies by hand: no gain in the merged flow.
- The number of lint findings is not a score: it agrees with reviewers only as often as chance where the kit's board won.

## Known faults

0. Code makes poor floorplans. Reviewers rejected all three boards for it: branch switches 15 mm from their sockets instead of equal columns, a header inside the printed outline round the sensors, a regulator in a far corner with its input led through the antenna connector. Next step: the LLM places the main parts, code seats the small parts round them, routes, stitches and simulates. Also named: print beside the wrong part, small pads flooded solid without thermal relief. Praised: crystal capacitors at the pins, dense ground vias, compact converters.
1. Small parts at crystals, sense pins and supply pins are placed too far away or turned. Largest gap to hand placement.
2. A chip too close to its neighbour leaves pins without exit: 13 of 16 candidates open on ah3; 0.8 mm more room cured it.
3. `clocked: U3 5mA` is accepted as the core's current step although a supply current is not one; the kit then reports too little harm (54 against 192 on lora). To be refused by `intent.py`.
4. `label:` can put a part on top of its label, turned so that printed pin names are wrong. The intent cannot fix a position.
5. `near:` ignores parts with more than two pads without saying so. `FIRST` needs full net names. Logos without pads stay outside the board. Texts off the board edge stay.
6. `kit finish` takes the lowest harm even within the noise; it should weigh back copper and copper loss among equals.
7. `top.png` and `bottom.png` show no tracks; `board.png` does.
8. A 50 ohm net gets an ordinary track unless a `TRACK` is typed.

## Open questions

- Is it better on boards never used for tuning? Four prepared cases are kept apart for that test and are not described here.
- Does lint, or a critic, improve boards against the same number of builds without it?
- Code: `haslam/src/haslam/layout/`, experiments: [tools/research/layout-kit](../../tools/research/layout-kit/README.md).
