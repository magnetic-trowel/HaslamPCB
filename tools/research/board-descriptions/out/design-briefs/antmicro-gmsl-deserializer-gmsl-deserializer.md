# Antmicro GMSL Deserializer Board: four GMSL2 camera links to two 4-lane MIPI CSI-2 outputs with Power-over-Coax

Corpus id: `antmicro-gmsl-deserializer-gmsl-deserializer` · Source: https://github.com/antmicro/gmsl-deserializer @ `43d9aad97bb4` (Apache-2.0) · Evidence: rich

## 1. Goal
A camera interface board that receives up to four GMSL2 serial camera links over coax, powers the cameras over the
same coax, and delivers the video as two 4-lane MIPI CSI-2 streams to a baseboard (e.g. a Jetson Orin baseboard)
through Antmicro's 50-pin dual-camera connector [S]. Users are vision and robotics engineers building multi-camera
systems [I]. Success: four cameras stream without errors while each receives up to 12 W over its coax [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| GMSL A-D | in (video) / out (power, back channel) | GMSL2 serial links (SIOA-D) with Power-over-Coax | 6 Gbit/s forward, 187.5 Mbit/s reverse [I]; 50 Ω coax; up to 12 W PoC per line | FAKRA ×4 | [S/B] |
| CSI-2 out | out | CSI0 and CSI1, each clock + 4 data lanes, plus camera I2C and VSYNC | D-PHY up to 2.5 Gbit/s per lane [I], 100 Ω differential | 50-pin FFC (Antmicro Dual Camera) | [S/B] |
| FFC power | in | 3.3 V and 5 V from the baseboard | — | same FFC | [B] |
| DC input | in | PoC and board power | 12 V class [A] | Molex Nano-Fit 1×2 SMD | [S/B] |
| Status LEDs | out | 10 LEDs | — | — | [B] |

## 3. Power
- DC input (DC_UNFUSED → fuse → DC_IN) [B].
- PoC supply +12V: LMR62014 boost (SW_12V/FB_12V, ~1.6 MHz) [B/I]; switched per channel (PoCA-D) with filter
  inductors separating DC from the GMSL signal [B/I]. 4 × 12 W = 48 W maximum, which suggests the PoC rail can also
  come straight from DC_IN [A].
- AP62301 bucks to +1V2 and +1V8 for the MAX96724 [B]; AP22615 current-limited switch for the FFC 5 V [B].
- MAX96724 supply budget ~1-1.5 W [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | GMSL ports | 4 × GMSL2 | [S] |
| REQ-2 | Output | 2 × 4-lane MIPI CSI-2 | [S] |
| REQ-3 | Power over coax | up to 12 W per line | [S] |
| REQ-4 | Baseboard interface | 50-pin Antmicro Dual Camera connector | [S] |
| REQ-5 | Power input | DC power connector | [S] |
| REQ-6 | Deserializer | MAX96724 | [B] |

## 5. What we care about (in priority order)
1. GMSL2 coax lines: 50 Ω single-ended from FAKRA to deserializer at 6 Gbit/s, AC coupling caps, return loss; PoC
   inductor network must present high impedance across the band without loading the signal [I].
2. MIPI CSI-2 pairs: 100 Ω differential, data lanes matched to their clock lane, to the FFC [I].
3. PoC power: up to 1 A per channel at 12 V through the PoC inductors and switches; heat in the bias inductors and
   switches [S/I].
4. Switching converters: boost and two bucks near the 6 Gbit/s receivers and the 25 MHz reference; keep switch
   nodes away from the SIO lines [I].
5. Reference clock: 25 MHz resonator for the MAX96724 [B].

## 6. Constraints
- Board connects to the baseboard through the 50-pin FFC; FAKRA connectors on an edge for cable entry [S/I].

## 7. Parts
- Required or named by the source: GMSL2 deserializer, FAKRA-class coax, Antmicro 50-pin dual-camera FFC [S].
- Used by the reference board (free to change): MAX96724GTN, LMR62014, AP62301 ×2, AP22615A, NTS0102, SN74LV1T125 ×2,
  TE FAKRA 7-2287906 ×4, Molex Nano-Fit SMD, Würth 50-pin FFC [B].

## 8. Open questions and assumptions
- DC input voltage range and how the full 48 W of PoC is supplied [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 75.0 × 60.0 mm, 237 footprints, 149 nets; 81 resistors, 60 capacitors, 19 inductors; silk "GMSL
Deserializer", 10/2025 [B].
