<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# doorman-bus-gw: friction log of a description-only brief-to-board test

Scope: every issue, gap and slow step met taking the Doorman S3 design brief (sections 1-8 only) through README Part 1
stages 1-11 with `pipeline.py`, in order met. Each entry: stage, what happened, cost, suggested fix. Not here: the
design -> [DESIGN.md](DESIGN.md); the review -> [REVIEW.md](REVIEW.md).
Keys: friction log, end-to-end test, brief to board, description-only, doorman-bus-gw, TC:BUS, ESP32-S3 module footprint, size search, IPC-2221B 30 V step

Environment: cloud container, 4 CPUs / 15 GB shared with one other design agent, native KiCad 10.0.8, no haslamq,
no sub-agent tool. Started 2026-12-05 12:57 UTC.

## Summary (ranked)

Every gate passed (build, board, preflight, size, layout 3/3, physics, warnings, review, fab). Ranked by cost:

1. **Size search grows the board over non-size failures (F17, F24).** Thermal-spoke-only and one router clearance error
   made 70 x 72 and 76 x 79 mm fail, so the board ended 83 x 86 mm for a "small" brief. Two hours of search and a much
   bigger board.
2. **Wall time of routing stages on a shared 4-CPU host (F18, F19, F20, F22).** About 30 min per layout attempt.
   Physics was lost once to the 2 h job limit because it saves nothing until the end. 4.4 h of 5 h total.
3. **The IPC-2221B 30 V step (F10).** One over-wide working range put the whole LV class at 0.6 mm (102 errors), and the
   finding did not name the net pair that set it. Fix: state working, not transient, voltages.
4. **Module footprint courtyard counts antenna clearance (F9).** The density reading was 99 %, so a custom footprint was
   needed before anything else worked.
5. **Brief gaps on the bus physical layer and supply budget (F4, F5).** The TC:BUS receiver and transmitter, and the
   current available from the bus, are invented assumptions (Q-1, Q-2, A-1). The review's one MAJOR (R-1, bus power
   margin at 14 V) comes from this.
6. **No independent review possible (F21).** No sub-agent tool, and the review gate accepts a self-review.
7. Smaller tool gaps: `ds`/`datasheet` cache split (F2, F3); no `lib.PNP` (F7); no anchored `d.place.fixed` (F8);
   no density options on `pipeline.py size` (F16); a locked stub that finish_board cannot remove (F22); a truncated fab
   detail and missing CPL rotation entries (F23).

## Log

Wall times: stages 1-2 (reading, parts, datasheets, design.py) 12:57-13:11; build iterations 13:11-13:21 (5 builds);
board 3 s; preflight 3 min; size 13:28-15:29 (4 layout attempts, the 4th killed by the 2 h job limit); preflight at
83 x 86 15:29-15:32; layout 15:32-17:07 (3 seeds, ~30 min each); physics 17:07-17:29 killed, rerun 17:29-18:01 (31 min);
warnings and review < 1 min each (18:01); fab 18:01-18:02 (49 s). Total 12:57-18:02, about 5 h, of which 4.4 h was
routing (size search, layout and physics).

| # | Stage | What happened | Cost | Suggested fix |
|---|---|---|---|---|
| F1 | 1 | The brief's buck AP63203WU (and AP63203QWU) had 0 in stock at JLC; switched to TPS62933 (carded in solar-small, 30 V, precision EN). | 3 min | none (the stock gate worked); BLOCKS.md could list in-stock alternatives per function |
| F2 | 1 | `haslamsynth ds TPS62933` returned LCSC's copy, which is TI's **Chinese** datasheet; I had to pass the TI URL. | 2 min | `ds` should try the maker's URL pattern first (as `datasheet` does for TI/ADI/ST) or warn when the text is mostly CJK |
| F3 | 1 | `ds C7435106` downloaded the LCSC PDF; a minute later `datasheet C7435106 --pages 4` called the same URL "not a PDF (text/html, 142 bytes)" and refused. Workaround: `datasheet --pdf <ds cache file>`. | 3 min | one fetcher and one cache for `ds` and `datasheet`; `datasheet` should look in the `ds` cache first |
| F4 | 1 (brief gap) | Facts the pipeline needed and the brief lacked, all invented as questions/assumptions: bus current budget (Q-1, 33 mA), transmitter sink current and whether the bus supply is current-limited (Q-2, 0.18 A), external supply voltage (Q-3, 12-24 V), enclosure holes/height/antenna window (Q-4), relay working voltage to ground (A-3, <= 50 V), ADC input nature (A-2), the TC:BUS physical layer itself (A-1: no public spec reachable). | 15 min of design reasoning | a brief template field for "interface physical layer" and "supply budget"; for a description-only test, a short list of the known missing facts |
| F5 | 1 (brief gap) | The brief names a "9-pin 2.54 mm terminal" (KF128, a fixed screw terminal) and in Constraints "one pluggable terminal strip". No 2.54 mm pluggable 9-pole in JLC stock; chose 3.5 mm pluggable KF2EDGR (31.5 mm long), which sets the board's minimum width. | 5 min | brief generator: flag a part that contradicts a constraint |
| F6 | 1 | JLC stock-sorted search lists ESP32-S3-WROOM-1-**N16R8** first: a 65 C ambient variant (DS Table 1-1); N8R2 is the 85 C one. Easy trap for a home-automation board behind an intercom. | caught by reading | `jlc --search` could print the temperature column first for modules |
| F7 | 2 | `haslamsynth.lib` has `NPN` but no `PNP`; used `NPN(..., symbol="Device:Q_PNP", description=...)`. | 2 min | add `lib.PNP` |
| F8 | 2 | `d.place.fixed` takes absolute x/y only; the size search needs edge-anchored fixed parts (`board_spec.py`), which only a hand `board.json` can state. So the geometry is split between `d.board` (outline) and board.json (fixed parts, zones), and the build answers `board.geometry: move them into d.board(...)/d.place.fixed(...)`, which would break the size search. | 5 min | `d.place.fixed(ref, edge=, along=/along_mm=, inset=, face=)` written anchored into out/board.json |
| F9 | 2-3 | KiCad's `RF_Module:ESP32-S3-WROOM-1` courtyard is a 48 x 41 mm T that includes Espressif's antenna clearance (15 mm past the module on three sides, 1402 mm2). The build's `layout.density` read 99 % on 56 x 58 mm and the size search would have started from 3200 mm2 of courtyard; flush-to-edge placement puts that courtyard 15 mm off the board. The footprint's pad 41 also has 12 vias of 0.2 mm drill (below JLC standard 0.3 mm: `layout.fab_minimums` warning). Workaround: a custom copy (body courtyard, board-wide keep-out strip beside the on-board antenna, 0.3 mm vias). | 15 min | haslamsynth: count a module's body, not its antenna clearance, in density; ship a project footprint for edge-mounted antenna modules; a `_ThermalVias`-free variant check |
| F10 | 3 | The IPC-2221B step at 30 V hit twice. (a) SW at 30.7 V (VIN 30 V) put the whole LV net class at 0.6 mm: 102 `rules.pin_escape`/`rules.pad_gap` errors on every 0.5-1.27 mm part, including unrelated pairs like comparator OUT-GND. (b) After narrowing, the TPS62933's BST (bootstrap on SW, +5.5 V) still reached 34 V and needed 0.6 mm from its 0.5 mm-pitch SS neighbour. Fixed by stating 24 V working limits (VIN 23.6 V -> BST 29.8 V), surges left to the TVSs (A-4). The messages say "narrow the nets' voltage ranges" but not which net pair set the class's clearance. | 4 builds, ~12 min | name the worst net pair behind each class/functional clearance in the finding; explain working vs transient voltage in the README's Domains section |
| F11 | 3 | Pipeline `build` takes 2 min on the first run (`haslamsynth jlc` looks up 42 codes at >= 1 s each), ~50 s after; a direct `haslamsynth build` 33 s. | 2 min | none needed; state it in the stage table |
| F12 | 3 | `haslamsynth jlc` printed "nearest basic" suggestions for extended resistors on its first run only; a later direct run listed new extended values (3.6 M, 12 Ohm 1210) without them. Five passives stayed extended until I picked basic values by hand (75 k / 24 k for 31.6 k / 10 k). | 5 min | print the suggestions on every run, from the cache |
| F13 | 3 | `findings.json` keeps waived findings with severity `error`; my count of `severity == error` gave 116 errors while the build said 4 waived. | 2 min (my misread) | a top-level `waived: true` per finding, or omit them from the error list |
| F14 | 5 | Preflight `intent.priors` WARNed that the module U2's **core** current was a class prior although its `I_A` was stated. What a module's "core" is (CPU clock edges inside the can, or the radio's PA bursts) is not documented; I stated the PA burst (0.25 A step, us edge, 10 Hz-10 kHz) [I]. | 5 min, one more build/board/preflight cycle (4 min) | document core facts for RF modules in intent-file-fields A4b |
| F15 | 5 | Preflight takes 3 min (the probe). Its probe reported a relation "unmet ... conflicts ['near-L1-U1']" (then `near-C21-U2.2` on the next run) with no explanation of the conflict. | — | say what the relation conflicts with |
| F16 | 6 | `pipeline.py size` has no `--start-density`/`--max-density`: the default starts at 25 % (83 x 85 mm for this design) and stops at 45 % (62 x 64 mm), so a "small" board is never tried. I ran `size_search.py` directly into the pipeline's `size/` folder with 0.35/0.55 and let `pipeline.py size --attempts 0` record it. | 5 min | pass the density options through `pipeline.py size` |
| F17 | 6 | **Size search grew the board for a non-size failure.** 70 x 72 mm: 0 unconnected, 3 DRC errors (1 `starved_thermal` on U3's GND pad, 2 `clearance` ADC_IN via vs a VIN track under the generated 0.6 mm functional rule: the router broke a rule it was given). 76 x 79 mm: 0 unconnected, only 2 `starved_thermal` (C12, D20 GND pads). Both counted as fails, so the search grew to 83 x 86 mm (24 % density) where it passed. `_only_minor_drc` (starved_thermal) is used only for the width stop, not for growing. | 4 attempts, 2 h wall; the board ended 3.7 x the courtyard area | treat thermal-spoke-only failures as fixable (refill/zone-connect step), not as "too small"; report the functional-rule clearance violation as a router bug |
| F18 | 6 | Each size attempt with `--time 900` (counted work) took 26-42 min wall on 4 shared CPUs (restart.py 4 attempts in parallel, plus power copper, finishing, DRC ~4 min). The 4th attempt was killed by the 2 h background-job limit. | 2 h for the size stage | a wall-clock estimate per attempt printed up front; fewer parallel attempts when the host is shared |
| F19 | 7 | `layout` with `--time 900`: s1 15:32-16:07, s2 16:07-16:39, s3 16:39-17:07, about 30 min wall per seed, 1.5 h for 3 seeds run one after another. All three passed (0 errors, 0 unconnected, parity 0, width ok). The router again left one GND stub on s3 (`track_dangling`, 0.41 mm), and each seed had one 0603 with asymmetric pad copper (tombstone check). | 1.5 h | run seeds in parallel when CPUs allow, or reuse the passing size-search attempt as seed 1 |
| F20 | 8 | The first `physics` run, chained after layout in one background job, was killed at the 2 h job limit about 22 min into physics. Nothing was saved, so it restarted from zero. | 22 min lost | physics should write each seed's result as it finishes and resume; README should warn to keep one stage per background job |
| F21 | 10 | No sub-agent (Agent/Task) tool in this session, so the stage-10 review could not be independent. I did a checklist review myself (REVIEW.md, marked NOT independent). The gate only checks that REVIEW.md is newer than design.py/parts.py, so a self-review passes it. | 20 min | the review gate could record who reviewed it (a header line) and flag a self-review |
| F22 | 9 | Physics took 31 min wall (17:29-18:01) and picked s3 (limits 22.1 + costs 12.1 mW_eq; s1 470, s2 141). s3 is the one seed with a `track_dangling`: a **locked** 0.41 mm GND stub that `finish_board.py` will not delete because it skips locked items. The warnings gate then FAILed on it. I acknowledged it in drc_warnings.json (GND inside the pour, harmless) rather than hand-edit the routed board. | 10 min | whatever locks pre-route copper should not leave open ends, or finish_board should delete a locked stub whose removal keeps unconnected at 0 |
| F23 | 11 | `fab` PASSed in 49 s (gerbers, BOM 43 lines all with LCSC numbers, CPL, 3 renders; independent `kicad-cli pcb drc --refill-zones` on fab/doorman-bus-gw.kicad_pcb: 0 errors, 0 unconnected, 16 warnings). The status detail is `txt[-300:]`, so it starts mid-word ("rman-bus-gw-bom.csv"). CPL: 14 polarised parts (all diodes, J1, J2, SW1/SW2, ...) have no rotation-table entry and must be checked by hand in JLC's preview. 17 of 43 unique parts are extended (module, SSR, buck, transistors, TVSs, connectors, inductor, bulk cap, LEDs). | 5 min | trim the detail at a word or line boundary; add DO-214/SMA, SOD-123, KF2EDGR and HRO Type-C entries to jlc_cpl_rotations.csv |
| F24 | result | The finished board is 83 x 86 mm for 66 parts, with the right third and the left middle almost empty (fab/doorman-bus-gw-top.png). The brief asked for "small" and the 70 x 72 mm and 76 x 79 mm attempts were nearly clean (F17). A person would ship the 70 x 72 board after a zone refill and one reroute. | the main miss of this test | as F17; also a "shrink to the courtyard bounding box + margin" pass after a passing layout |

## Status after the fix pass (2026-12-05)

| Entry | Status | Where |
|---|---|---|
| F7 | fixed: `lib.PNP` | `haslamsynth/lib.py` |
| F9 | fixed: `layout.density` counts a part's body when its courtyard is > 2.5x the body and reaches > 3 mm past it (KiCad's ESP32-S3-WROOM-1: 1978 → 517 mm²); `size_search.py` reads the corrected figure from report.md | `haslamsynth/layout.py` |
| F10 | fixed: `rules.pin_escape`/`rules.pad_gap` name the net pair and voltage ranges that set the clearance and advise working, not transient, voltages; README Domains note | `emit/project.py`, `dru.py`, `layout.py`, synth README |
| F16 | fixed: `pipeline.py size` passes `--start-density`, `--max-density`, `--shrink`, `--local-retries`, `--no-local` | `synth/scripts/pipeline.py` |
| F17, F24 | fixed: size attempts are classed pass / local (0 unconnected, width ok, only starved_thermal + ≤ 3 clearance) / width / size; a local failure no longer grows the board. On this run's saved attempts the search picks 70 × 72 mm (was 83 × 86) and tries 65 × 67 next. After a passing layout the stage reports how far the outline could shrink (s2: ~70 × 86 mm, −17 %) | `synth/scripts/size_search.py`, `pipeline.py` |
| F20 | fixed: physics writes each seed's outputs atomically and reports progress per seed; README: one long stage per background command | `synth/scripts/pipeline.py`, README Part 1 |
| F21 | fixed: review gate requires `Independent: yes`; this design's review is marked `Independent: no`, so the gate now FAILs until an independent review exists | `synth/scripts/pipeline.py` |
| F22 | fixed: `finish_board.py` deletes a locked dangling track segment when its removal opens no connection (checked on s3: track_dangling 1 → 0, DRC and unconnected unchanged) | `synth/scripts/finish_board.py` |
| F23 | partly fixed: the fab detail is trimmed at a word boundary; one cited CPL rotation added (HRO TYPE-C-31-M-12); diode and other package rotations stay flagged because JLC's zero orientation follows each part's tape | `pipeline.py`, `fab_outputs.py`, `jlc_cpl_rotations_extra.csv` |
| F18, F19 | open: ~30 min per routing attempt on 4 CPUs | — |
| F2, F3, F8 | open | — |
