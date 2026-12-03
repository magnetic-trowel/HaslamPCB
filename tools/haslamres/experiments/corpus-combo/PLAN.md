<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# corpus-combo: selective necks, land balance and the physics width verdict, one pass over the stored control

Status: planned 2026-12-02, before any result (one-board smoke on omgs3-carrier only). Code: branch
`width/corpus-combo` (3b6e1f53 = width/physics-verdict + width/pad-balance, which contains width/selective-neck) +
bf563639 (postpass_job: a chain step may be any `python -m` command) + 93076726 (`--measure-all`, corpus_netlist.py,
pad_balance_check.py).

## Questions

(a) Make `--neck selective` power_copper's default in layout.sh? (b) Enable pad_balance in finish by default?
(c) Does the physics width verdict change which corpus boards / methods pass, and is anything it passes bad?

## Design

One job per board over control-w48's stored bridge outputs (method 288a499c, seeds 0 and 1), the 147 boards of
width-beyond-class part 1. The task is prepared once per board; each arm's output is scored by the control's own
scorer (rescore_runs, score v14) in one call, paired with the untouched output (`control`). Arms, power_copper always
`--mode vector --vector-out zones`:
- `zones_neck`: `--neck all` (layout.sh's default today)
- `zones_pads`: `--neck none`
- `zones_selective`: `--neck selective`
- `zones_selective_bal`: zones_selective, then `python -m haslam.route.pad_balance IN OUT` (fix mode, DRC-gated,
  defaults: margin 0.75, low-k variant, board thickness, declared ramp else 3 K/s)
Measured on every arm (control included), on a refilled copy: width_human (share_x, share_neck, deficit; subset
power); tombstone_check `--model ratio` and `--model physics`; pad_balance's judge (report only: warnings, would-be
remedies by type, hazards by cause); width_check.py, both verdicts per net (one run reports both), on a netlist from
corpus_netlist.py: the brief's rails / grounds / switch nodes that the DC plan gives a current, i_max = 3 x (power_copper's
current_margin) the typical plan current, voltage from the brief; nets without a plan current are not judged (about
30 % of corpus power nets have one, width-beyond-class). Derived ground return on by default.

## Decision rules (fixed now)

Paired per board and seed, 95 % board bootstrap.
(a) `--neck selective` as default if: share_x within 0.02 of zones_pads (or its interval overlaps zones_pads'), tombstone
    warnings (ratio and physics) not above zones_neck's, and cp1, cpk, completion and every DRC type equal to
    zones_neck's (no board loses clean status). Else no (or undecided if the intervals do not separate).
(b) pad_balance in finish by default if, against zones_selective: physics tombstone warnings lower with the interval
    excluding 0, no cost (cp1, cpk, completion, DRC types, validity), share_x and width_check verdicts not worse.
    Copper removed / added and hazards by cause reported.
(c) The verdicts compared net by net on the control (and per arm): fail_ipc vs fail_physics; every net where they
    disagree is listed; a sample of physics-pass / ipc-fail nets inspected for being actually bad (long thin runs at
    real current, i.e. hot rise or drop near the limit).

## Cost

Pre-check (3 boards: argos-demo, ohwr fmc-dio, pocket-reform motherboard, the heaviest of W10 at 3.4 CPU-h) before
the 147. W10 (4 arms, fewer measurements) cost 20.9 CPU-h for the 147 boards, median 4.7 CPU-min per board; the smoke
board took 8 CPU-min here vs W10's ~2.4 min wall. Estimate and the sprint limits (40 CPU-h per arm, 0.5 CPU-h per
board-run) checked against the pre-check before submitting. Owner exp-corpus-combo, priority 5, 2 CPU, 3 h per job as
in W10 (`--kicad`); a board that needs more is given more and recorded here.

## Pre-check (3 boards, both seeds, all arms; 2026-12-03) and sizing of the 147-board run

| board | CPU-h (W10) | wall h | peak MB |
|---|---|---|---|
| cnes argos-demo | 0.18 (0.14) | 0.19 | 608 |
| ohwr fmc-dio-16ch | 0.50 (0.83) | 0.45 | 822 |
| elithper pocket-reform motherboard | 2.81 (3.40) | 2.49 | 947 |

All 30 arm runs valid, no fallback, DRC identical in every arm, both width verdicts and both tombstone models measured.
Surprising: the physics tombstone judge flags 448 of 744 small parts on the untouched control (pad_balance's judge: 375
hazards, 355 of them "no remedy within 3 mm"), at the undeclared ramp (3 K/s, J-STD-020's maximum); the fix step only
added copper (18 remedies, 26.1 mm2 added, 0 removed; physics warnings 256 -> 238 on its runs). width_check at
3 x plan current fails ~1/3 of judged nets on the control under either verdict (22 ipc, 23 physics of 68).
Sizing: cost 0.8x W10's on the same boards; W10 was 20.9 CPU-h for 147 boards, so ~17-25 CPU-h in all (~5 per arm,
limit 40); heaviest board 2.81 CPU-h over 10 runs = 0.28 per board-run (limit 0.5): no board split off. Timeout 4 h
(pocket-reform ran 2.5 h wall). Memory 2 GB (peaks < 1 GB; an 8 GB request kept width-beyond-class part 4 queued
~30 h on this memory-bound host). The 3 pre-checked boards are reused; 144 jobs submitted.
