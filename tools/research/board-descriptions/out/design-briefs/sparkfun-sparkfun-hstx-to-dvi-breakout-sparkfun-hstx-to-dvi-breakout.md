# SparkFun HSTX to DVI Breakout: 22-pin FPC to HDMI-connector adapter for DVI output from RP2350 / Pi 5

Corpus id: `sparkfun-sparkfun-hstx-to-dvi-breakout-sparkfun-hstx-to-dvi-breakout` · Source: https://github.com/sparkfun/SparkFun_HSTX_to_DVI_Breakout @ `817bf5a05a6e` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A small adapter that takes the 22-pin HSTX flex connector of the SparkFun IoT RedBoard RP2350 (also the camera/display
connector of a Raspberry Pi 5) and presents an HDMI receptacle carrying DVI video [S]. It adds the level shifting of
the DDC/hot-plug lines and a 5 V boost needed by the DVI side [S]. Success: a monitor detects the source and shows a
stable picture over a standard HDMI cable [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 22-pin FPC | in | 4 TMDS-like pairs (CK, D0-D2), SDA/SCL, hot-plug, 3.3 V, GND | HSTX differential, ~250-370 Mb/s per lane for 640×480-800×600 [I]; 100 Ω | 0.5 mm 22-pin RA FPC | [S/B] |
| HDMI | out | DVI: TMDS clock + 3 data, DDC (5V_SCL/5V_SDA), HPD, CEC, +5 V | TMDS 100 Ω diff; DDC 5 V I2C | HDMI type A receptacle (SMD) | [S/B] |

## 3. Power
- 3.3 V from the host via the FPC [B].
- AP3602 regulated charge pump generates 5 V for the HDMI +5 V pin (DDC pull-ups, sink EDID; ≥55 mA by HDMI spec)
  [B/I].
- No protection devices listed [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input connector | 22-pin flex, HSTX / Pi 5 display pinout | [S] |
| REQ-2 | Output connector | HDMI (DVI signalling) | [S] |
| REQ-3 | Level shift DDC and hot-plug between 3.3 V and 5 V | yes | [S] |
| REQ-4 | 5 V boost for the DVI side | yes | [S] |

## 5. What we care about (in priority order)
1. TMDS pairs from FPC to HDMI: four 100 Ω differential pairs, matched within each pair and roughly between pairs;
   continuous reference plane, minimal stubs [I].
2. Charge pump: small switching source (~hundreds of kHz-MHz [I]) next to the video pairs [I].
3. DDC/HPD level shifting: I2C at 100 kHz, 3.3 V ↔ 5 V (MOSFET/resistor shifter) [B/I].

## 6. Constraints
- Tiny breakout (1 inch class); FPC and HDMI connectors on opposite edges [I].
- SparkFun standard silkscreen and ordering notes [B].

## 7. Parts
- Required or named by the source: 22-pin flex connector, HDMI connector [S].
- Used by the reference board (free to change): AP3602 charge pump, 0.5 mm 22-pin RA FPC, SMD HDMI-A, 5 resistors,
  3 capacitors, 1 transistor [B].

## 8. Open questions and assumptions
- Whether series resistors or AC coupling are needed on the TMDS lines for HSTX drive levels [A].
- Exact 22-pin pinout (RP2350 HSTX vs Pi 5 FPC) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 25.4 × 25.4 mm, 30 footprints, 33 nets [B].
