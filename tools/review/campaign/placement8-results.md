# R8 placement replay

**Settle the model’s floorplan before routing.** Joint projection delivered 30 clean edits on 36 fresh starts. The raw model delivered six. Keep the original layout and corridor proposal as options. Decide among them with routed measurements. The currents in [these fixtures](briefs.py) are diagnostic tests. The [source audit](placement8-inputs.md) explains which paths they cover and which assumptions need confirmation.

## Ordinary decisions routed again

All 36 board/seed starts were rerouted from the same inputs with the revised projector. The six methods generated 216 logical trials and 173 distinct router calls. Each row includes 12 development starts and 24 held out.

| Method | Native clean | DC usable | Held-out clean | Median seconds |
|---|---:|---:|---:|---:|
| Raw model request | 6 | 6 | 4 | 63.0 |
| Stock poses | 29 | 28 | 18 | 53.2 |
| Automatic without model | 29 | 28 | 18 | 55.3 |
| Local R7 | 30 | 30 | 18 | 54.1 |
| Joint R8 | 30 | 30 | 18 | 55.9 |
| Corridor alternative | 30 | 30 | 18 | 53.5 |

Joint rescued 24 failed model requests and retained all six clean requests. Local made 20 clean requested edits and got the other 10 clean results by returning stock. Every deterministic method hit the same three power0 session failures and three usb2 edge-rule violations. Stock and automatic left one buck5 route open each.

* Against stock, joint had lower probe loss 20 times, higher 7 and overlapping mesh ranges once. Eight were unavailable. The median fine-mesh ratio on comparable cases was 0.774. Both drop and loss fell on 18 pairs and rose on four.
* Against local, joint had lower loss 10 times, higher six, seven overlaps, seven identical samples and six unavailable. The corridor alternative compared with joint gave seven lower, nine higher, six overlaps and 14 unchanged inputs.
* Against human layouts, joint had lower loss 8 times and higher 16, with 12 unavailable. The median fine-mesh ratio was 1.254. Both drop and loss fell in six pairs and rose in 16.
* Of the 24 starts with a comparable human, a machine layout dominated the human on seven for the two DC axes. The human dominated every measured machine layout on 14. Among 30 starts with a measurable machine frontier, the corridor method contributed a distinct survivor on 13, joint on 11, local on 10, automatic on six and stock on five. Multiple methods can contribute on the same start. An uncertain tie survives.

Median probe loss in mW on fresh stock/joint pairs usable for both. Human references are shown once when independently usable. A dash means withheld.

| Circuit | Pairs | Stock | Joint | Human |
|---|---:|---:|---:|---:|
| analog1 | 3 | 0.00349 | 0.00240 | 0.01035 |
| analog2 | 3 | 0.03876 | 0.02327 | 0.01498 |
| buck5 | 2 | 7.240 | 7.357 | 7.733 |
| buck6 | 2 | 47.126 | 36.760 | – |
| down1 | 3 | 57.282 | 63.326 | 14.071 |
| linear | 3 | 6.220 | 5.091 | 0.609 |
| motor | 3 | 105.751 | 35.649 | – |
| power0 | 0 | – | – | 3.275 |
| up1 | 3 | 6.852 | 3.504 | 4.964 |
| up3 | 3 | 6.093 | 5.683 | 3.534 |
| usb1 | 3 | 0.01959 | 0.01835 | 0.01541 |
| usb2 | 0 | – | – | – |

On motor/347, loss on the 1 A battery probe fell from 90.39 to 26.61 mW at 0.20 mm width. On down1/211 the joint input, switching and output tracks were 0.20, 0.20 and 0.442 mm wide. The human used 1.5 mm on all three. Probe loss was 63.33 versus 14.07 mW. On linear/347 the corresponding quarter-amp comparison was 5.09 versus 0.609 mW at 0.20 versus 1–2 mm. See the [separate copper-edit study](finish8-results.md) for post-route recovery on the initial panel. The [seven-board starting-width pilot](placement8-feedback-results.md) found a feedback regression despite better DC on every board.

## Original trials and numerical refresh

The model had ordinary instructions, measurements, suggested placements or both. Each arm used the same 24 held-out starts. The table covers the refresh. Cells show native-clean count, usable DC count and median service seconds per logical attempt. Stock and automatic outcomes repeat across the four arms. Local uses R7’s bounded projection, joint resolves moves simultaneously and corridor takes the first distribution alternative when present. Stock keeps seed poses and auto starts from the declared loads and drive.

| Held-out instruction | Raw | Stock | Auto | Local | Joint | Corridor |
|---|---:|---:|---:|---:|---:|---:|
| Ordinary | 4 / 4 / 38.2 | 17 / 16 / 62.2 | 16 / 15 / 82.1 | 16 / 16 / 57.8 | 16 / 16 / 54.9 | 16 / 16 / 53.2 |
| Measurements | 4 / 3 / 31.1 | 17 / 16 / 62.2 | 16 / 15 / 82.1 | 15 / 14 / 61.0 | 18 / 17 / 56.5 | 15 / 15 / 67.8 |
| Suggestions | 5 / 4 / 36.3 | 17 / 16 / 62.2 | 16 / 15 / 82.1 | 15 / 14 / 69.0 | 18 / 17 / 51.2 | 16 / 15 / 52.8 |
| Both | 2 / 1 / 36.6 | 17 / 16 / 62.2 | 16 / 15 / 82.1 | 16 / 15 / 58.9 | 15 / 14 / 54.4 | 16 / 16 / 56.5 |

Joint delivered 66 clean requested edits versus 45 for local. Local returned 16 clean stock rollbacks and one model gave no move. On 95 nonempty requests, median RMS correction fell from 0.283 to 0.142 mm. Joint retained every requested angle. Local missed 167. Joint sometimes moved more parts. On 60 requests adjusted by both, joint gave lower RMS on 57 but retained 736 of 1,013 exact target poses versus 831 locally. The largest joint shift was 21.73 mm. Always inspect the displacement summary.

Among the 85 nonempty requests with a router session, preflight flagged all 71 failed raw layouts and accepted all 14 clean ones. Two development cases had conservative padless-body warnings despite passing the native checks. Across all 96, joint had 12 native failures, 16 missing sessions and one open route. Trying stock only when joint failed would yield 71 clean outcomes at 1.30 attempts on average. Trying corridor before stock added none.

Against stock the refreshed joint method had lower probe loss on 44, higher on 16 and no comparison on 36. Against local, 26 lower, nine higher, eight overlaps, 12 identical samples and 41 unavailable. Against humans, 13 lower, 34 higher, 49 unavailable. The corridor estimate predicted the measured direction correctly on only 15 of 30 decisive changes.

The first frozen projector delivered 59 clean held-out results including 58 actual edits. The refresh changed 49 held-out joint commands. Seven missing sessions and two open routes became clean. One clean route became open. On all 144 decisions the joint clean counts were 102 then 114. The first run used 319 new routes, 26 archived local projections and 144 original routes. The refresh carried forward 236 identical generated inputs, 144 original routes and 12 human references, and routed 111 changed inputs. Treat these as related runs under different load.

## Independent field panel

The predeclared panel used ordinary requests for analog1, buck5, buck6, down1, linear, up3 and usb1 at all three seeds, with ten development and eleven held-out starts. Each cell gives **logical uses / distinct files**. Only native-clean inputs advanced to fields. DC, worst copper loss, peak pickup and loop inductance require separate valid observations. Pair comparisons can lose further coverage. Repeated human references appear three times per circuit.

| Run and methods | Uses | Clean | DC | Copper | Pickup | Loop L |
|---|---:|---:|---:|---:|---:|---:|
| First · Raw + joint + stock | 63/57 | 48/42 | 47/41 | 44/38 | 31/26 | 24/20 |
| First · Six methods | 126/99 | 111/84 | 109/82 | 100/73 | 69/49 | 53/36 |
| First · Six + human | 147/106 | 129/90 | 127/88 | 118/79 | 81/53 | 62/39 |
| Refresh · Raw + joint + stock | 63/57 | 48/42 | 47/41 | 44/38 | 31/26 | 24/20 |
| Refresh · Six methods | 126/102 | 111/87 | 109/85 | 100/76 | 69/51 | 53/38 |
| Refresh · Six + human | 147/109 | 129/93 | 127/91 | 118/82 | 81/55 | 62/41 |
| Fresh · Raw + joint + stock | 63/57 | 47/41 | 46/40 | 43/37 | 30/25 | 23/19 |
| Fresh · Six methods | 126/102 | 109/85 | 107/83 | 98/74 | 67/49 | 51/36 |
| Fresh · Six + human | 147/109 | 127/91 | 125/89 | 116/80 | 79/53 | 60/39 |

On fresh routes, joint versus stock had lower DC probe loss on 12, higher on six, one overlap and two unavailable. For **AC copper loss** it had zero lower, seven higher, one overlap and 13 unavailable. Against humans, joint had lower pickup on eleven and higher on one, with nine unavailable. Switch-node loss fell on all nine comparable pairs. The cold verifier withheld incomplete U7 drive and unresolved contacts. These are separate objectives.

## Evidence and reproduction

* [Replay](placement8.py) used 144 archived R7 first decisions across 12 boards, three seeds and four instruction arms. It makes no new model calls or token comparison. Development used analog1, buck5, down1, linear, up1 and usb1 at 211 and 347. Held out were those six at 569 plus all seeds of analog2, buck6, motor, power0, up3 and usb2. Circuits and seeds repeat.
* Use a new campaign directory and the pinned R7 router, KiCad verifier and [cold checker](cold8.py). Follow the script headers for staging, planning, routing and grading. The [numerical refresh](placement8_refresh.py) reused only identical pose commands on identical inputs under identical settings. The [ordinary crossover](placement8_crossover.py) rerouted all distinct commands in balanced orders, two copies per order and seed before aliases. No choices used measured outcomes.
* The common router got a nominal 95 seconds, two rounds, finish and recheck off. Times charge planning after snapshot load and router-reported seconds on each use, excluding prior placement, model latency, CAD staging and independent verification. Machine load matters. Fresh rerouting changed feasibility for 9/173 identical commands. Five missing sessions and two opens recovered and two new opens appeared. All 25 joint/stock probe directions resolved in both runs agreed. A separate [lower-contention replay](placement8_contention.py) recovered three timed-out buck6 sessions and retained three matched successes. All original failures remain counted.
* Each grade rechecked refill, DRC, opens, mechanical fit, circuit identity, fixed roles, rules and evidence hashes. Pose audits confirmed 6,324 changes in the first run, 6,332 in the refresh and 1,697 in the fresh reroute. Native mechanical screening omits padless bodies, reported separately. The reviewer now warns about fixed pad edges before routing. All 16 native usb2 pad-edge flags in three starts and the human reference were visible from saved geometry under the project rule. This advisory leaves selection unchanged.
* Probe power sums independent declared DC tests. Direction requires disjoint samples on distinct 0.50 and 0.25 mm meshes and compatible evidence. Fine values use 0.25 mm. Field comparisons requested 0.42 and 0.32 mm meshes, separately checking valid excitations and coverage per axis. These are model samples. They cannot establish numerical error bounds, board efficiency or hardware performance.
