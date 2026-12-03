<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# placement-approach: haslam's own placement, power_approach and power_repair on the power width bench

Status: planned 2026-12-03, before any result (one control smoke: rails_whole+rwr+z buck_tssop s1 = README's 0.0 neck).
Code: branch width/placement-approach 51ab0d2d (+ 4610ed97, a width_gate_coverage fix). Bench:
tools/research/routing/power_width_bench (README "Placement arms", "Haslam-placed arms"; docs W4 item 5).

Arms, seeds 1-3, the four bench boards, `--time 120`: controls rails_whole+rwr+z and nd_corridor_end on the bench hand
placement (re-run here, same host and builds as the arms); hp+rwrz, hp+ndce (haslam's placer, defaults); hpa+rwrz,
hpa+ndce (+ power_approach=1); hp+rwrz+rep, hp+ndce+rep, hpa+rwrz+rep (+ power_repair, <= 4 tries). ndce arms need the
patched fork build haslam-freerouting-fork-06d2686-neck3, built here from tools/research/routing/freerouting-patches.
Seed portfolio: hp+rwrz with placement seeds 1-6; per board keep the placement whose routed result is best by
(completion, DRC errors, physics width fails, neck mm), compared with single-seed hp+rwrz (seeds 1-3).

Measures per arm x board (mean of seeds and per seed): neck mm, physics width fails (width_check default), unrouted,
DRC errors, hot loops (placement.json: buck/boost cells on obd_u301, decap loops elsewhere), wall time.
Rule (parent, fixed now): an arm that loses completion, adds DRC errors or lengthens a hot loop > 20 % is worse
whatever its width. Verdicts asked on power_repair and power_approach; if power_repair or the seed portfolio wins, a
sprint spec for the shared host (haslamres sprint vs control-w48, sprint suites + power / buck / boost / battery boards, priority 5),
submitted only after its CPU-h estimate passes the sprint limits.

Shared-host adaptation (no code change): power_width_bench expects a native kicad-cli; a shim on PATH runs haslambench's
KiCad container ($PWB_ROOT/shim, env $PWB_ROOT/env.sh). Results in $PWB_ROOT/results,
placement cache $PWB_ROOT/results/_placed. One haslamq job per arm x board x seed, 1 CPU, owner
exp-placement-approach, priority 5.
