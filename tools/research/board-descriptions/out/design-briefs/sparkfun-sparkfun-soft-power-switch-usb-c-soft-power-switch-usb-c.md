# SparkFun Soft Power Switch - USB-C: push-button soft power switch with MCU feedback and USB pass-through

Corpus id: `sparkfun-sparkfun-soft-power-switch-usb-c-soft-power-switch-usb-c` · Source: https://github.com/sparkfun/SparkFun_Soft_Power_Switch_USB-C @ `488c64fd7a1f` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
An inline power button for battery or USB powered projects (e.g. an enclosed Thing Plus): a tap turns the load on,
the microcontroller can see presses and turn power off, and a long hold (~7-10 s) forces power off [S]. It sits in a
USB-C cable path, passes USB data through, and lets current flow back for charging a battery on the target [S].
Success: µA-level quiescent draw when off, 2 A continuous / 4 A peak load, temperature- and tolerance-insensitive
behaviour from a digital flip-flop design [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C in (VIN) | in | power and USB 2.0 data | 1.8-5.5 V (5 V nominal); 2 A cont, 4 A peak | USB-C receptacle | [S/B] |
| USB-C out (VOUT) | out (reverse for charging) | switched power, USB data pass-through | same | USB-C receptacle | [S/B] |
| PUSH | out | button state, open drain, low = pressed | needs external pull-up | 1x6 breakout | [S] |
| OFF | in | drive high to force fast power-off | logic high | 1x6 breakout | [S] |
| BTN | in | external button to GND | — | breakout pad | [S] |
| GND, VIN, VOUT | power | breakouts | — | 1x6 | [S] |
| LEDs | out | VIN and VOUT indicators (cuttable) | — | 2 LEDs | [S] |

## 3. Power
- Input 1.8-5.5 V, nominal 5 V [S].
- Switch: P-channel MOSFET high-side pass element controlled by a 74LVC1G175 D flip-flop with 74LVC1G14 Schmitt
  inverter and 74LVC1G17 buffer, per a TI application note [S/B/I].
- Protection: self-resetting 2 A PTC fuse [S]. Quiescent current: very low µA [S].
- Bidirectional current allowed for charging a battery on the output side [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input voltage | 1.8-5.5 V, 5 V nominal | [S] |
| REQ-2 | Load current | 2 A continuous, 4 A peak, fuse protected | [S] |
| REQ-3 | Quiescent current | very low µA | [S] |
| REQ-4 | Forced off | hold button ~7-10 s | [S] |
| REQ-5 | USB data | feed-through between the two USB-C ports | [S] |
| REQ-6 | Size | 1" × 1" PCB | [S] |
| REQ-7 | Pads for an external larger button | yes | [S] |

## 5. What we care about (in priority order)
1. Power path: VIN → fuse → P-MOSFET → VOUT at 2 A continuous (4 A peak); copper and fuse resistance cause voltage
   drop at 5 V; wide pours [S/I].
2. USB 2.0 data feed-through: D+/D- pair between the two receptacles, 90 Ω differential, short and symmetric, no
   stubs [S/I].
3. Long-hold timing RC and logic inputs are high-impedance (µA design): keep away from the switching power path and
   leakage paths (clean board) [I].
4. Button and ESD: external button lead can carry ESD into logic inputs [I].

## 6. Constraints
- 1 × 1 inch board [S]; SparkFun Qwiic-style 2-layer, 1 oz copper, HASL (silk notes) [B].
- USB-C on two edges (in and out) [I].

## 7. Parts
- Required or named by the source: 74LVC1G175 D flip-flop; 2 A resettable fuse; two USB-C connectors [S].
- Used by the reference board (free to change): SN74LVC1G14DCK, SN74LVC1G175DCK, SN74LVC1G17DCK, 5.2 mm SMD
  tactile switch, 3 transistors [B].

## 8. Open questions and assumptions
- CC/PD handling: whether CC lines pass through or are terminated (only VBUS and D+/D- implied) [A].
- MOSFET R_DS(on) at 1.8 V gate drive [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 25.4 × 25.4 mm, 61 footprints, 36 nets; 12 resistors, 4 capacitors, 1 diode, 2 LEDs, 3 transistors;
silk fab notes "Copper Weight: 1oz", "Finish: HASL" [B].
