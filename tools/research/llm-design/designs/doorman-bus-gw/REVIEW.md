<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# doorman-bus-gw: design review (stage 10)

Scope: checklist review of the doorman-bus-gw schematic (`design.py`, `parts.py`, `out/report.md`) against
[design-review-checklist](../../../../../docs/topics/workflow/design-review-checklist.md). Not here: layout review
(routed-board DRC and physics are in the pipeline's status); tool issues -> [FRICTION.md](FRICTION.md).
Keys: doorman-bus-gw review, REVIEW.md, pin review, TPS62933, ESP32-S3-WROOM-1, GAQY252G3S, TLV7031
Reviewer: the designer agent of the 2026-12-05 end-to-end test (self-review; no sub-agent tool was available)
Independent: no

**Not independent.** The designer wrote this review: the session had no way to start a fresh reviewer (no sub-agent
tool; a remote session would not see the uncommitted design). It follows the checklist item by item, but a second
reader must still review before an order (FRICTION.md F21).

Read: TPS62933 DS SLUSEA4D (TI, English, p.3-6, p.21, p.28-32); ESP32-S3-WROOM-1 DS v1.8 (p.3, 10-14, 27-28, 41);
GAQY252G3S DS Rev 1.2 (p.1-5); XL-1615RGBC-RF DS p.3, p.8. Not read (ratings from LCSC listings, `[S]`): BCP53/BCP56,
MMBT3906, SS210, SMAJ28A/CA, USBLC6-2SC6, TYPE-C-31-M-12, KF2EDGR, TS-1187A, JVJ capacitor, SWPA4030 inductor,
TLV7031 (card reused from obd-solar). No TC:BUS specification was available: every bus number rests on A-1 and Q-1/Q-2.

## Findings

| Id | Severity | Finding | Source | Action |
|---|---|---|---|---|
| R-1 | MAJOR (open, Q-1) | At the 14 V bottom of the bus range the limiter delivers 0.36-0.41 W (`bus_power_min`) against ~0.35 W for an ESP32-S3 connected to Wi-Fi (90-100 mA): no margin; heavy TX traffic browns out through the 7.1 V UVLO and restarts | calc bus_power_min, esp32_avg_input_power; ESP32 DS Table 6-4 p.28 | ask the customer for the bus budget (Q-1); firmware modem-sleep; R4 sets the limit |
| R-2 | MINOR | D6 (SMAJ28A) clamps at 45.4 V at its rated 8.8 A, above U1's 32 V VIN abs max: only the EXT_PWR path reaches VIN unlimited (the bus path is behind the 33 mA limiter and Q3's 80 V) | TPS62933 DS 6.1 p.5; SMAJ28A listing [S] | accept for a 12-24 V adapter input; a series resistor or a 60 V pre-regulator if EXT must survive surges |
| R-3 | MINOR | C1 (10 uF 50 V X5R 1206) keeps ~2 uF at 23.6 V (`rating.dc_bias`); TI recommends 10 uF of decoupling; C3 220 uF bulk sits beside it | TPS62933 DS 10.2.2.9 p.33 | add a second 10 uF or a 1210 part if layout allows |
| R-4 | MINOR | COUT 2 x 22 uF 10 V X5R 0805 keep ~20-25 uF at 3.3 V: above the 15 uF minimum, below the 40 uF typical | DS Table 10-2 p.32 | acceptable; a third 22 uF if the module's TX steps show droop |
| R-5 | MINOR | ADC_IN reversed (-24 V) is clamped only by IO2's protection diode through R32 (0.16 mA); the ESP32 DS gives no injection current rating | ESP32 DS v1.8 Table 6-1 p.27 (VDD33 only) | add a BAT54S clamp on ADC_SNS if reversed wiring is plausible |
| R-6 | MINOR | RGB LED green/blue VF 2.6-3.4 V from a 3.3 V anode: dim or dark on high-VF parts | XL-1615RGBC DS p.3 [S: listing VF] | accept (indicator); customer to confirm |
| R-7 | MINOR | GAQY252G3S: 2.5 A only at 25 C; 1.3 A at 80 C; Pout 0.625 W at Ron max exceeds 0.4 W | DS p.2, p.4 curve | HZ-3; state "2.5 A pulsed" to the customer |
| R-8 | INFO | IO1 and U3 see BUS_DIV up to 1.75 V while +3V3 is still off (C3 charging to the 12.2 V UVLO, ~80 ms): ~0.1 mA into IO1's clamp through 11 k | calc | accept (short, current-limited) |
| R-9 | INFO | KiCad SOP-4 3.8x4.1 P2.54 pads (0.55 x 1.45 on 5.5 mm rows) differ from GAQY252G3S DS p.5 recommended (0.8 x 1.2 on 6.0 mm rows); overlap is good, pads narrower | DS p.5 | accept; check the first assembled boards |
| R-10 | INFO | RGB footprint from EasyEDA: pins 3/4 corners may be swapped against DS p.8 (G and B), pads larger than recommended | DS p.8 | firmware maps colours |

## Pin review (checklist §P)

| Part | Pin | Netlist | Datasheet meaning | OK |
|---|---|---|---|---|
| U1 TPS62933 | RT (1) | open | float = 500 kHz (Table 7-1 p.3, EC p.6) | yes |
| | EN (2) | 3.3 M / 300 k from VIN, 100 k from VBUS | precision EN 1.21/1.17 V, Ip 0.7 uA, Ih 1.4 uA (p.6, Eq. 3-4 p.21); max 4.8 V < 6 V abs | yes |
| | VIN (3) | VIN 4.4-23.6 V, C1, C2, C3 | 3.8-30 V; 32 V abs (p.5) | yes (R-2) |
| | SW (5), BST (6) | L1; C4 100 nF 25 V BST-SW | 100 nF >= 16 V X5R (10.2.2.5) | yes |
| | SS (7) | C5 33 nF | TPS62933 (not -P/-O): SS, >= 6.8 nF, do not float (p.4) | yes |
| | FB (8) | 75 k / 24 k | 0.8 V ref: 3.30 V | yes |
| U2 ESP32-S3 | EN | 10 k / 1 uF, SW1 to GND | RC recommended 10 k / 1 uF (p.41) | yes |
| | IO0 | 10 k pull-up, SW2 | strap: 1 = SPI boot (Table 4-1 p.13) | yes |
| | IO3, IO45, IO46 | open | straps at internal defaults: IO45 pulled down (3.3 V flash), IO46 down | yes |
| | IO19/20 | USB D-/D+ via U4 | native USB | yes |
| | IO40/41 | 100 Ohm to J1 via U5 | JTAG MTDO/MTDI, free with USB-JTAG | yes |
| | IO35-37 | open | free on the quad-PSRAM N8R2 (octal variants use them) | yes |
| U3 TLV7031 | IN+, IN- | BUS_DIV, BUS_REF <= 3.36 V at the clamp | inputs to 7 V independent of V+ (DS 5.1) | yes |
| U6 GAQY252G3S | LED | 330 Ohm from IO11: 6.4 mA | 5-30 mA recommended (p.3) | yes |
| | load | J1.3/J1.4, <= 40 V | 60 V abs, 48 V recommended (p.3) | yes |
| U4, U5 USBLC6 | VBUS | VBUS (U4), +3V3 (U5) | reference rail of the clamp | yes |

## Every design (§G)

- Requirements: each REQ has a verification in design.py; REQ-1's bus behaviour can only be verified on a real bus
  (Q-2 open).
- Voltage ranges: the 24 V working limit (A-4) is what keeps U1's BST under 30 V (IPC-2221B 0.1 mm class); surges
  above it are the TVS's, which is how IPC-2221B treats working voltage.
- Waivers: re-read; each still true (D5/D6 values, R32, VBUS, relay fuse).
- Junction temperatures: Q3 0.78 W for 0.16 s at start-up and Q2 ~0.9 W in 2-6 ms pulses on SOT-223 tabs; U1 at
  0.1 A average is far below its 19.3 C/W RθJB limit.
