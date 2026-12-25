<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12: power-net track width

Scope: ways to give a power net its track width that were tried, measured and not adopted, and one parked line. Entries
that already exist elsewhere are not repeated: router re-widening patch 0001 and the electrical gate
([dead-ends-2612](dead-ends-2612.md) §3, §1), `neck_floor=class`, wide-only pin necks and thermal rings
([dead-ends-2611d](dead-ends-2611d.md) §13, §16-§20).
The measurements behind the line: [power-net-track-width](routing/power-net-track-width.md).
Keys: power_approach, power_repair, hp+rwrz, hpa+rwrz, seed portfolio, width_role_floor, width_current_margin, to_class, gfix-auto-widen, stubs, fat_pins, corridor, rails_first, rails_whole, rewiden, pad_balance, width/placement-approach

## 1. Placement term for power-pin approaches, and picking the best of several placements

**Dead** (2026-12-04, 120 runs: 4 boards, seeds 1-3; portfolio seeds 1-6).

- **Tried:** `power_approach=1`: a second, cooler anneal that shortens and clears the straight segment from each small
  power pin to its partner. Separately: route placement seeds 1-6 and keep the best routed board.
- **Evidence:** with haslam's rails router the routed neck grew 7.5 mm a run (1 pair better, 4 worse) with 2 more
  physics width fails. With Freerouting it fell 3.7 mm (6 better, 2 worse), but 2 more connections stayed open. The best
  of six seeds was no better than the mean of three on obd_u301 (7.7 mm both, 3 against 3.3 fails), and longer on
  dense_cross (6.3 against 3.5 mm, for 0 against 1.3 fails).
- **Why:** a straight-segment cost does not see where a whole rail has to go
  ([power-net-track-width W4.4](routing/power-net-track-width.md)).
- **Reopen if:** the placer can price the rail's routed tree, not a segment.
- **Code:** on main, off (`haslam.place.power_room`). Branch `width/placement-approach` 8542f4e13, to be kept as tag
  `archive/width/placement-approach`. Table: `tools/haslamres/experiments/placement-approach/REPORT.md`.

## 2. Move-and-repair of necked power nets after routing

**Not adopted** (same 120 runs).

- **Tried:** `haslam.route.power_repair`: face the partner to the pin or push a blocker away, rip the nets on the moved
  parts, route again, and keep the result only when nothing gets worse.
- **Evidence:** after haslam's rails router -0.8 mm of neck a run (3 better, 1 worse, 11 pairs), 1 fewer physics fail,
  no open or DRC error added; one dense_cross run of three did not finish. After Freerouting no try was kept in 12 runs.
  On the boards where it acted wall time rose 1.4x (obd_u301) and 2.1x (dense_cross).
- **Why:** the default router is Freerouting, where it does nothing.
- **Reopen if:** a rails-first router becomes the default.
- **Code:** on main, not called by any flow (`haslam.route.power_repair`); branch as in §1.

## 3. Width floors in the routing plan

**`width_current_margin` dead, `width_role_floor` overtaken** (2026-11 and 2026-12).

- **Tried:** size each power net's class from its DC-plan current; or plan every rail, ground and switch node at 1.5x
  the board's default class width.
- **Evidence:** current-sized classes changed the width deficit by +0.004 [-0.007, +0.015]: the current was known for
  499 of 1,682 power nets. The role floor moved cpk 0.787 -> 0.827, undecided.
- **Why:** 1.5x is a hand-set multiplier, not physics. Since then the plan estimates a current for every rail (#219), the
  bridge retries only nets that need more than the neck (#281), and the finish widens and pours loaded rails.
- **Reopen if:** nets still fail the physics width check after the finish because the router left no room.
- **Code:** on main, both 0 (`haslam.route.constraints`).

## 4. Widening switch nodes and narrowed nets to their class width

**No gain** (branch `gfix-auto-widen`, 2026-12-03).

- **Tried:** `power_copper` option `to_class`: grow switch nodes and nets the router narrowed back to class width.
- **Evidence:** corpus width deficit -0.018 against -0.016 for plain widening. On obd_u301 BB_SW2's narrow length fell
  26 -> 17 mm.
- **Why:** class width is not a current. Widening those nets to what their current needs is the live question.
- **Reopen if:** the class width is itself derived from the net's current.
- **Condition met (2026-12-25):** for rails, whose class widths come from their current since #219 and #281; `to_class` was not rerun.
- **Code:** on main, off (`power_copper.to_class`).

## 5. Bench-only router arms

**Not adopted** (4 boards, seeds 1-3, `tools/research/routing/power_width_bench/README.md`).

- **Tried and lost:** `stubs` (locked breakout stubs), `fat_pins` (a larger landing shape in the DSN), `corridor` (a
  neck retry that first searches a full-width route).
- **Evidence:** `corridor` cut neck by 10.6 mm a run but left 3 more connections open (4 on obd_u301 in 3 runs), its
  form that widens at the end 0 more. `stubs` still left 42 mm necked on obd_u301 and helps only with
  `start_necked` off, which cost closed connections in a sprint ([dead-ends-2611d](dead-ends-2611d.md) §19).
- **Never run on the corpus:** `rails_first`, `rails_whole` and `rewiden` (haslam's critical grid router lays or widens
  the rails, `haslam_arms.py`). On the bench `rewiden` was better in 12 of 12 pairs without an open or an error. They are
  candidates, not dead ends.
- **Reopen if:** as §3.
- **Code:** on main, in the bench and `haslam.route.pad_stubs`.

## 6. Parked: balancing the copper at the two lands of a chip part

- **Built:** `haslam.route.pad_balance`, finish part `balance`, off
  ([tombstone-land-balance](routing/tombstone-land-balance.md)).
- **Measured:** bench physics warnings 24 -> 8. On the corpus its own judge fell 3,460 -> 3,258, but `tombstone_check`
  rose 3,312 -> 3,350 (294 runs, `tools/haslamres/experiments/corpus-combo/REPORT.md`).
- **Left:** run `tombstone_check` on the pass's own input board, so that both judges see the same copper, then decide.
- **Code:** on main; branch `width/pad-balance` 030a72528, contained in `width/placement-approach`.
