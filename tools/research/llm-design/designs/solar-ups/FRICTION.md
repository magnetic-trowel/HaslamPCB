<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# solar-ups: friction log of an end-to-end HaslamPCB test

Scope: every issue, stumbling block and inefficiency met while taking a brief to a JLC-ready board with this repo's tools,
in the order met. The brief: a panel MPPT charger into a 13 V lithium battery, a regulated ~12.1 V load bus, wall-wart
fallback, maximum efficiency, and time-of-use control from a FireBeetle 2 ESP32-C6. Each entry gives what happened,
what it cost, and a suggested fix. The design itself is in DESIGN.md.
Keys: friction log, end-to-end test, brief to board, solar-ups, LM74700, IPC-2221B, pin escape, parametric search

Environment: a fresh cloud container (4 CPU, 15 GB), no haslamq dispatcher, no board corpus, root user, KiCad 10.0.8
from setup.sh.

## Summary (ranked by what it cost or would have cost)

1. **Clearance rules make common power ICs unusable on a 12 V-class solar input** (F10, F11). Under the generated
   IPC-2221B B2 functional spacing, an LM74700 (SOT-23-6) on a panel input has adjacent pins 31-50 V apart, so they
   need 0.6 mm. The pads are 0.35 mm apart.
   - Pad-to-pad is exempt (the package sets that spacing), but `rules.pin_escape` still fails by 13 um.
   - The only outs are a waiver (and the layout's DRC will then flag the escape tracks) or a different topology.
   - Every 24 V system or charge-pump gate driver above ~16 V hits the same wall.
2. **Part selection is a manual datasheet trawl** (F2, F6, F7, F8). `parts search` is keyword-only; `--basic` with a
   category word returns nothing.
   - What decided this board's parts were parametrics nothing indexes: Vds/Rds(on)/Qg, inductor Isat/DCR, DCM vs
     CCM-only light-load mode (LM5175 vs LM5176), and whether KiCad has a footprint.
   - That took about 40 % of the design time.
3. **A vendor land pattern fails the fab profile's pad-to-pad minimum** (F12). TI's CSD18543Q3A (KiCad
   VSON-8 NexFET) has a 0.14 mm S-G gap, against JLC's 0.15 mm. The only remedy was lowering the board clearance
   and waiving `layout.fab_profile`.

## Log

| # | Stage | Cost | What happened | Suggested fix |
|---|---|---|---|---|
| F1 | setup | 25 min | `bench/scripts/setup.sh --all`: the Freerouting fork's Gradle build failed on the first attempt ("Plugin org.gradle.toolchains.foojay-resolver-convention 1.0.0 not found"); setup's retry succeeded a minute later. Likely the JDK's cacerts did not yet hold the proxy CA. The message suggested "rate limit or network?", which sent me checking the network. | Print the Gradle cause line. Import the proxy CA into the JDK before the first Gradle call. |
| F2 | parts | 20 min | `haslamsynth parts search MOSFET --basic` (and "inductor", "schottky") returns nothing; only MPN-family guesses ("CSD185", "TMPC1265") found parts. | Parametric filters (Vds >=, Rds <=, Qg <=, Isat >=, DCR <=, package) over the JLC API's attribute fields. |
| F3 | parts | 5 min | `designs/BLOCKS.md` has no row for the FireBeetle 2 ESP32-C6 card and socket footprint that solar-small already made; found by reading solar-small. | Add reusable cards (FireBeetle, TPS62933 3V3 block) to BLOCKS.md. A `haslamsynth card copy` would help too. |
| F4 | datasheets | 5 min | `haslamsynth ds BQ24650` picked LCSC's Chinese-language PDF. Passing the TI symlink URL worked. | Prefer the manufacturer URL (ti.com/lit/ds/symlink/<mpn>.pdf, analog.com, ...) over LCSC's copy; flag non-English text. |
| F5 | symbols | 5 min | `haslamsynth sym '<regex>'` ran > 2 min (timeout) scanning every `.kicad_sym`; grep over the files was instant. | Cache a symbol name index. |
| F6 | architecture | 15 min | Integrated buck-boost parts (TPS55288 class) would have halved the part count. Nothing in the docs says whether their 0.5 mm-pitch QFN/HotRod power pins work on 2 layers with JLC's rules, so I chose external FETs (LM5175 + 4 x CSD18543) as the known-good path. | A "power-stage class vs layer count" note in the workflow docs, or a feasibility probe on one footprint. |
| F7 | footprints | 10 min | Part choice followed KiCad footprint availability: no KiCad footprint for Bourns SRP1265 inductors, the DC-005 barrel jack, or 2410/6125 SMD fuses (the JFC2410 fuse failed `lib.footprint_missing` at build and was swapped to a Littelfuse NANO2 451). | `parts search` could flag "no KiCad footprint for this package" per result. |
| F8 | parts | 10 min | LM5176 vs LM5175: the CCM-only vs DCM/skip light-load mode, which decides standby efficiency, is in the datasheet's MODE-pin text only. | See F2. |
| F9 | parts | 5 min | Barrel-jack pin polarity (which pad is the centre pin) is read off KiCad's symbol graphic; the CUI drawing was not machine-readable. Recorded as Q-4. | — (inherent); a pin-map field in the card source was enough. |
| F10 | build | 45 min | **IPC-2221B B2 at 31-50 V vs SOT-23 ideal-diode controllers.** LM74700 GATE and VCAP ride up to 13.9 V over ANODE (DS 6.5). With a 25 V panel, VCAP to GND (pins 1-2) reaches 38.9 V. With a reversed panel under a battery-held PV_IN, GATE to CATHODE (pins 5-4) reaches 39.5 V. The generated functional rule needs 0.6 mm; the pads are 0.35 mm apart. `rules.pad_gap` passes (the part bridges spaced domains, so its own pads are exempt), but `rules.pin_escape` fails: a 0.127 mm track centred on the pad passes 0.587 mm from the neighbour. The real geometry can escape on the far side of the pad, but routers centre tracks. Every design with a high-side charge-pump driver over a >16 V input hits this. Waived, with the expected DRC risk logged below. | Within a bridging part's pin field, let a track approach a pad at the package's own pad-to-pad spacing (`.kicad_dru`: tracks vs `memberOfFootprint(ref)` pads at the footprint's minimum own gap), and have `rules.pin_escape` use the same. The package already sets that spacing. Alternatively, model off-centre escape for corner pins. |
| F11 | build | 10 min | The wall side's version of F10 came from my over-wide declarations. A reversed wall wart at -16 V (the TVS clamp, not a real wall wart) made VLOAD to GATE 31 V. Putting WALL_EN in the wall-input domain interval-summed it against WALL_RAW. Narrowing the reversed magnitude to 13 V (the adapter's own voltage) and moving WALL_EN to LV fixed it. The fix was easy only after reading `emit/project.py` to learn that net-class clearance is the worst pair *within the net's own domain*. | `rules.pin_escape` should name the pair voltage and where it came from ("WID_G - VLOAD reaches 31 V: WALL_RAW -16 V (domain WALLRAW) vs VLOAD 15 V"), so the designer can see which range to question. |
| F12 | build | 10 min | `rules.pad_gap` on 5 x CSD18543Q3A: TI's land pattern (KiCad `VSON-8_3.3x3.3mm_P0.65mm_NexFET`) has a 0.14 mm S-G gap, below the JLC profile's 0.15 mm "SMD pad to pad". Lowering the board clearance to 0.127 mm (JLC track spacing is 0.10) then raised `layout.fab_profile`, which I waived. The board-wide floor dropped only because of one footprint's own pads. | A per-footprint own-pad floor in the `.kicad_dru` (vendor land patterns set their own gaps), keeping the board floor at the fab figure. |
| F13 | build | 2 min | `rating.voltage` on the BQ24650's SRP-SRN (±0.5 V) reported -15 V: two independent nets joined by a 10 mOhm sense resistor. A `d.v_rel` fixed it. Every current-sense pair needs one by hand. | Infer the relation for nets joined only by a resistor with a stated `v_across` (or a sense-resistor card). |
| F14 | build | 2 min | `rating.power` on the 10 Ohm VCC filter resistor assumed the full 25 V across it (62.5 W). The fix was `v_across`/`p_diss`, but it was not obvious that `Wiring.R` passes them through. | The message could say "pass v_across=/p_diss= to w.R(...)". |
| F15 | build | 2 min | The reference design's BAT54C (30 V) bootstrap diode fails `rating.voltage` at a 25 V panel + REGN. That is a correct catch, and the datasheet's own BOM part was too weak. | — (worked as intended) |
| F16 | preflight | 10 min | **Bug, fixed here.** `d.converter(..., f_sw_Hz=300e3)` stored the frequency on the returned object but never wrote it to haslam's facts. haslam reads a cell's frequency from the controller's part fact, so preflight warned `intent.cells: cell:buck:U3: missing f_sw_Hz` although the design stated it. obd-solar never saw this because its part cards also carry `haslam=dict(f_sw_Hz=...)` with the same values. | `converter()` now writes `f_sw_Hz` as a part fact (test in `test_converter.py`). A/B: obd-solar's intent file is identical apart from `why` text. |
| F17 | preflight | 10 min | `intent.priors` flagged the FireBeetle although its card states `I_A`. `I_A` is the average draw; physics wants the transient step as `core_I_A`/`core_t_s`/`core_f_Hz` (intent-file-fields.md). The preflight line was cut mid-word ("state parts.M1.cor -> state parts.M1.core_I_A"), and the card copied from solar-small carries the same gap. | Print the line whole; have `haslamsynth` warn at build when a module/IC card gives `I_A` but no core fields. |
