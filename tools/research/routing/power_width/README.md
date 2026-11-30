<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Power-net width testbed and metrics

Scope: the tools behind [power-net-necking-2611](../../../../docs/research/routing/power-net-necking-2611.md): a corpus
testbed where each net the human drew wide gets a net class at the human's width, and width and physics proxies
measured identically on the human's and a method's routing. No board data here: tasks are built in `$PW_WORK`
(default `/var/tmp/$USER/power-width`) from the haslamres task cache (`$HASLAMRES_TASK_CACHE`).
Keys: power-net width testbed, human-width classes, pw_measure, pair resistance, hottest-track rise, slot semaphore

| Step | Tool | What it does |
|---|---|---|
| 1 | `pw_scan.py OUT.jsonl ID...` | per board: signal width w_s (the width with the most track length), wide nets (trunk width w_h >= max(0.38, 1.5 w_s) mm, >= 8 mm of track, >= 2 pads) |
| 2 | `pw_make.py SCAN.jsonl ROOT` | per board with wide nets: the route task's input with class `PW_<w>` (priority -1000, so it wins KiCad's composite class) on each wide net; `nets.json` with i_max = IPC-2221 current of w_h at 10 C |
| 3 | `measure.sh REPO TASK BOARD OUT --ref` | refill zones, then `pw_measure.py`: on the human routing, picks the pad pairs the human joined with wide copper |
| 4 | `mkbatch.py ARM SEEDS ROOT [route options]` | one `corpus_arm.sh` job per task and seed (route, DRC, measure) for haslamq |
| 5 | `pw_table.py RUNS CONTROL ARM...` | paired per board and seed: share of wide length below 0.95 x class width away from pads; nets whose hottest track rises > 20 C at i_max; pair opens; unconnected, DRC, vias |
| - | `sprint_primary.py EXP...` | a haslamres experiment's paired unconnected ratio (95 % bootstrap over boards) and DRC by type |

`route_arm.sh` waits for one of `PW_SEM` (10) lock files before its budget starts: the host's Freerouting slots
(`HASLAM_FR_SLOTS`, about 23 here) are shared by every session, and a route that waits for one inside its budget
loses its repair rounds; `pw_table.py` drops any run whose log shows such a wait.
