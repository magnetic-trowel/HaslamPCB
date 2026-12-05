<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# dcdc-50v-buck: design review

Scope: schematic and stated-fact review of `design.py`/`parts.py` (5 V / 1.5 A build) against
[design-review-checklist](../../../../../docs/topics/workflow/design-review-checklist.md), plus the round-4 layout's physics (seed s2).
Keys: LMR38020SDDAR, review, PFM variant, input capacitor, junction temperature, fuse, TVS, DC jack
Reviewer: the designer agent of the 2026-12-05 end-to-end test (self-review; no sub-agent tool was available)
Independent: no

**Not independent.** No Agent tool was available, so the designer wrote this review (FRICTION.md F27).
Read a second time with that bias in mind; every BLOCKING/MAJOR item below needs a second reader.

## What was read and what was not

| Source | Read | Notes |
|---|---|---|
| LMR38020 datasheet, TI ZHCSOE3C (Jan 2022, Chinese edition; English SNVSBX8 not fetched, F2) | yes | Pin table p.3, abs max p.4, ROC p.4, thermal p.5, EC p.5-6, s.8.3, s.9.2.2 |
| SS310B (MDD) datasheet | yes | VRRM, VF 0.85 V at 3 A, RθJA 60 K/W (note 2 copper) |
| DC-005-A200 (XUNPU) datasheet | yes | 30 V rating, -30..70 C |
| SWPA8040S150MT (Sunlord) datasheet | no | the cached file was an ISO certificate (F3); Isat 3.4 A is LCSC's page [S] |
| SMBJ54A, 0466002.NRHF, KF128, PZ254V, electrolytic C1, 1210 MLCC DC-bias curves | no | values from part pages [S] or memory (marked) |
| ISO 16750-2, ISO 7637-2 | no | standards not held; levels in A-1 are from memory, so §A items are questions |
| Brief s.1-8 | yes | s.9 (reference board) deliberately not read |
| haslam physics, s2 `eval/status.json` | yes | values tagged [I] (model output) |

Verdict scale: BLOCKING (do not fabricate), MAJOR (fix or accept in writing before fab), MINOR, NOTE.

## Findings

### B-1 BLOCKING: U1 junction temperature over the rating at the worst corner

haslam s2: U1 dissipates 0.730 W at 50 V, 1.5 A, 85 C ambient and reaches **151.4 C** (rise 66.4 K) [I]; seeds s1/s3 give
151.5 / 152.6 C. Limit: TJ max 150 C (abs max and ROC, DS p.4); ROC note 4 derates lifetime above 150 C; TSD trips at
163 C (DS p.5), so the part keeps running but out of rating.
The design's own calc `tj_u1_max` says 107.3 C, because it assumes 35 K/W and a 0.64 W hand loss. haslam's rise implies
~91 K/W effective on this board: the 50 x 35 mm board has 2 layers, the GND pour is broken up by the input stage, and U1 sits
at the top edge. **The calc and DESIGN.md are wrong** and must not be quoted as the thermal verification of REQ-3.
Options (any one):
(a) derate the output to ~1.2 A above 40 V at 85 C, and write it into REQ-2/REQ-3;
(b) more copper under the EP: a solid B.Cu GND island around the thermal vias, and move U1 off the edge;
(c) lower f_sw to ~250-300 kHz with a 22-33 uH inductor. No efficiency curve is cited for that point, so the loss must be re-derived.
Margin needed: ≥ 1.5 C, so even (b) alone may suffice. Re-run physics after the change.

### M-1 MAJOR: input ceramic capacitance after DC bias, and haslam's VIN supply peak

DS s.9.2.2.6 (p.21) requires ≥ 4.7 uF of ceramic on VIN, rated for VIN and preferably 2 x VIN. C2 and C3 are 4.7 uF 100 V 1210 X7R,
9.4 uF nominal. At 50 V a 100 V X7R 1210 keeps roughly 40-50 % (from memory, no DC-bias curve read). That leaves ~4 uF effective,
at the minimum, so it is a question rather than a finding by itself (checklist C.3).
What makes it MAJOR: haslam reports an unclaimed `supply.peak` of **7.85 V** on U1.VIN, 6.5x its default reference [I].
A hand calc of the bulk ripple, I·D(1-D)/(f·C) = 1.5 x 0.1 x 0.9 / (388 kHz x 4 uF), gives 87 mV, so the 7.85 V is an edge spike
from the hot loop, not bulk ripple.
Its default basis ("5 % of the rail, CMOS noise margin") does not fit a power pin. With VIN at 60 V, though, a 7.85 V spike
still leaves 17 V below the 85 V abs max.
Action:
- read the C2/C3 DC-bias curve;
- consider a third 4.7 uF, or 2.2 uF 100 V 0805 parts placed closer to pins 1/3;
- have a reviewer confirm whether haslam's supply peak is credible.

### M-2 MAJOR: fuse F1 at 112 C

haslam: F1 runs at 112 C at the worst corner (rise 27 K over 85 C), against an 85 C class rating [I]. Separately, a 2 A fuse that
carries 1.19 A (`i_in_max` at 7.4 V, full load) is at 60 % of its rating before temperature derating.
Littelfuse's 466-series rerating curve (from memory) takes roughly 15-20 % off at 85 C.
Check the 0466 rerating and its voltage rating against 60 V; from memory it is 63 V DC, so a question.
A 2.5 A or 3 A part of the same series is probably the fix.
Also §A.16: the interrupting rating (from memory 50 A at rated voltage) has not been checked against a battery's prospective
fault current. It is a question until the datasheet is read (Q-4).

### M-3 MAJOR (question pending sources): vehicle transients

A-1 rests on ISO 16750-2 load dump test B (centrally suppressed) for a 24 V system, Us* ≤ 58 V, and on ISO 7637-2 pulse levels.
**All are from memory; the standards were not read.** By checklist C.3 they are questions:
- D2 SMBJ54A: VBR min 60 V at 25 C [S]. Its temperature coefficient (from memory, about +0.1 %/K) lowers VBR to ~54 V at -40 C.
  A 58 V suppressed dump then drives D2 into conduction for the whole event (checklist §A.14, obd-solar M-3).
  A 600 W 10/1000 us rating does not cover a 350 ms dump.
- If the customer's 50 V is a 48 V industrial bus rather than a vehicle, A-1 does not apply. Ask (Q-4).

### m-1 MINOR: LMR38020**S**DDAR is the PFM + spread-spectrum variant

DS p.3 orderable table: S = no FPWM, spread spectrum yes. Consequences:
- Light-load PFM: at the LED-only load (~1.3 mA) the converter skips pulses. That is fine for a supply module and it lowers
  standby current (IQ 40 uA, DS p.5).
- Output regulation in PFM is -1.5 / +2.5 % (DS p.7). The declared `V_OUT=(4.90, 5.0, 5.10)` max of 5.10 is below the PFM
  worst case of 5.125 V, so either widen V_OUT max to 5.13 V or say why light-load accuracy does not matter.
- Spread spectrum helps cable emissions; haslam's worst is 22.5 dBuV/m against 30 [I].

### m-2 MINOR: L1 saturation against the high-side current limit

ISC (high-side limit) is 2.6 / 3.2 / 3.8 A min/typ/max (DS p.5); L1 Isat is 3.4 A [S] (LCSC page; the datasheet was not read, F3).
In an output short a max-limit part can drive L1 past Isat. The current then rises faster, but the cycle-by-cycle limit still
ends each pulse; with the 131 ns minimum on-time at 60 V, the overshoot past 3.8 A is small.
Read the Sunlord datasheet and confirm Isat at 85-120 C; L1 runs at 120 C [I].

### m-3 MINOR: J2 DC jack rated 30 V / -30..70 C

XUNPU datasheet: 30 V, -30..70 C; the brief wants 50 V and -40..85 C. This is waived as `rating.voltage J2` and recorded as
Q-2/HZ-4. The waiver is still true. The board has no silkscreen label "≤ 30 V" yet (Q-2's default promises one).
Add the label text before fab.

### m-4 MINOR: resistors near U1 at 118-131 C

haslam: R2 (EN bottom, 22 k) reaches 131 C against a 125 C class reference; R1/R4/R5 reach 121-124 C [I]. They dissipate almost
nothing, so the heat comes from U1 through the copper. Thick-film 0603 parts are usually rated to 155 C (from memory), so this is
probably fine, and it goes away with B-1's fix. EN threshold drift with temperature: VEN-H is 1.1-1.4 V over temperature
(DS p.5), so UVLO-on is 6.1-7.8 V. The top of that range is above the 7.4 V minimum VIN in `V_IN`.
`en_von` uses the typical 1.25 V only. **Raise R2 to 24 k or 27 k** (UVLO-on 5.6-7.1 V at 24 k), or start V_IN at 8 V
(the brief says 8 V).

### m-5 MINOR: LED1 has no LCSC number

The fab review copy's BOM (`fab_outputs.py --allow-open`) lists LED1 (green 0603) with an empty LCSC column, so JLC would not place it.
Pick a basic green 0603 LED and give it `lcsc=`. Also check the CPL rotations of D1, D2, J2, LED1 and U1 in JLC's preview;
fab_outputs.py has no rotation table entry for them.

### Notes

- N-1 Pins (§P):
  - EN: divider from VIN. It may not float (DS s.8.3, p.10); EN max is VIN + 0.3 V; at 60 V the divider gives 10.8 V, which is fine.
  - RT: 68 k to GND gives 388 kHz (DS eq. 2), inside the 200-2200 kHz ROC.
  - FB: 120 k / 30 k gives 5.00 V. VREF 1.0 V is ±1.5 % for FPWM; the PFM part's VREF tolerance is folded into the ±2.5 % above.
  - PG: open, allowed by DS p.3 ("can be left open").
  - BOOT: 100 nF to SW, as DS s.9.2.2.7.
  - EP to GND, per DS p.3.
  - SW: 85 V abs max; haslam overshoot 3.8 V over 50 V [I].
- N-2 D1 SS310B: VRRM 100 V, VF 0.85 V at 3 A (DS). haslam gives 117 C; the design's calc gives 135 C at 0.8 W.
  Both are under 125/150 C. The calc used the DS's 5 x 5 cm copper RθJA, which this board does not have, so haslam's figure
  is the better one, but the two disagree on loss (79 mW in haslam vs 0.8 W hand). haslam uses typical, not 8 V/1.5 A worst,
  current; recheck.
- N-3 Waivers re-checked (§G.22):
  - `protect.threat VIN_RAW`: still true (F1 + D1 + D2).
  - `rating.voltage J2`: true (m-3).
  - `rating.voltage D2` (transient): true but rests on M-3.
  - `+5V` overcurrent/entry_fuse/esd: U1 hiccup limit; no output ESD part. That is acceptable for a module; NOTE for the customer.
- N-4 Requirements: REQ-3's verification (`tj_u1_max`) is invalid until B-1 is fixed; REQ-4 met (50 x 35 mm; tallest part
  C1 10.5 mm). REQ-5 met with Q-3's header.
- N-5 The 12 V variant (Q-1) was not reviewed beyond its BOM delta. It needs its own physics run: higher Vout means higher loss.

## Open items ([S]/[I]/memory facts a verdict rests on)

1. U1 Tj 151.4 C and effective ~91 K/W: haslam model [I] (B-1).
2. C2/C3 effective capacitance at 50 V: memory (M-1); the VIN 7.85 V supply peak [I].
3. F1 temperature 112 C [I], 0466 rerating, voltage and interrupting ratings: memory (M-2).
4. ISO 16750-2 / 7637-2 levels and the SMBJ54A VBR tempco: memory (M-3).
5. L1 Isat 3.4 A [S] (m-2).
