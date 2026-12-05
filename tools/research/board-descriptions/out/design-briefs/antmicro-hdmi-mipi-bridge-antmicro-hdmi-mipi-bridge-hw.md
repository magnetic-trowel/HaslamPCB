# Antmicro HDMI-MIPI Bridge: two-channel HDMI to MIPI CSI-2 converter

Corpus id: `antmicro-hdmi-mipi-bridge-antmicro-hdmi-mipi-bridge-hw` · Source: https://github.com/antmicro/hdmi-mipi-bridge @ `6c683289a319` (Apache-2.0) · Evidence: partial

## 1. Goal
Let an embedded vision platform (Jetson, Coral and similar Antmicro baseboards) capture HDMI video as if it were a
camera: two independent channels each convert an HDMI input into a 4-lane MIPI CSI-2 stream using Toshiba
TC358743XBG bridges [S]. Success: two HDMI sources (up to 1080p60 [I]) are received simultaneously and appear as CSI-2
streams on the host through one 50-pin FFC [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| HDMI 1, HDMI 2 | in | TMDS video + DDC, HPD, CEC, +5V | TMDS up to ~1.65 Gbit/s per lane (1080p60) [I]; 100 Ω | HDMI type A receptacles (or FFC assembly variant) | [S/B] |
| CSI-2 out | out | two 4-lane CSI-2 (CSI1, CSI3) + spare 1-lane (CSI2) | D-PHY up to 1 Gbit/s/lane [I]; 100 Ω | 50-pin 0.5 mm FFC, Antmicro unified pinout | [S/B] |
| Control | both | I2C1/I2C3, SPI, UART3/4, GPIO1-4, resets | 3.3 V | same FFC | [B] |
| Power | in | +5V and +3V3 from host | via FFC | FFC | [B/I] |

## 3. Power
- Input +5V / +3V3 from the host over the FFC [I/B].
- Per channel: TLV733 LDOs make 1.2 V (core, CH*_1V2) and 2.5 V (CH*_2V5) from 3.3 V; analog AVDD33 filtered from 3V3
  [B]. TC358743 draws ~0.3-0.5 W per channel [I, confirm from datasheet].
- HDMI +5V supplied to the receiver side (HDMI*_POWER) for DDC/EDID; TPD8S009 gives HDMI ESD and 5 V level handling [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | 2 independent HDMI to CSI-2 | [S] |
| REQ-2 | Bridge | Toshiba TC358743XBG | [S] |
| REQ-3 | CSI-2 output | two 4-lane interfaces on one 50-pin FFC | [S] |
| REQ-4 | Assembly variants | standard HDMI connectors or FFC connectors | [S] |
| REQ-5 | Host compatibility | Antmicro 50-pin camera FFC pinout | [S] |

## 5. What we care about (in priority order)
1. HDMI TMDS pairs: 100 Ω differential, intra-pair skew tight, ESD device (TPD8S009) in line with minimal stubs,
   continuous reference [I].
2. CSI-2 D-PHY output: 4 data + clock pairs per channel, 100 Ω, lanes length-matched to clock, routed to the FFC [I].
3. BGA bridge breakout (TC358743XBG, 0.65 mm pitch BGA [I]) with its decoupling on 1.2 V, 2.5 V, 3.3 V and filtered
   analog supplies [I].
4. Reference clock: 27 MHz oscillator per channel, kept away from the TMDS and CSI pairs [B/I].
5. DDC I2C level shift/buffer (PCA9517) between 5 V HDMI DDC and 3.3 V [B].

## 6. Constraints
- Single FFC to the host; both channels share it [S].
- Two assembly variants share the board [S].

## 7. Parts
- Required or named by the source: 2× Toshiba TC358743XBG [S].
- Used by the reference board (free to change): 2× TLV73312, 2× TLV73325 LDOs, 2× PCA9517A, 2× TPD8S009, 2× 27 MHz
  oscillators, 2× Molex 47151 HDMI-A, WE 50-pin FFC [B].

## 8. Open questions and assumptions
- Maximum resolution/frame rate per channel (TC358743 supports up to 1080p60) [A].
- Host supplies both +5V and +3V3 on the FFC, or only one [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 68.0 × 45.0 mm, 121 footprints, 145 nets; 26 resistors, 54 capacitors; title "HDMI-MIPI Bridge"
rev 1.3.2 [B].
