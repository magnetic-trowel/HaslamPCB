# Dual Camera to GMSL Serializer CSI Adapter: splits a dual-camera FFC into two GMSL serializer inputs

Corpus id: `antmicro-dual-gmsl-serializer-adapter-dual-camera-to-gmsl-serializer-csi-adapter` · Source: https://github.com/antmicro/dual-gmsl-serializer-adapter @ `2ef65e727ef5` (Apache-2.0) · Evidence: rich

## 1. Goal
A passive-signal adapter that takes the two MIPI CSI-2 camera streams of Antmicro's OV5640 Dual Camera Board on one
50-pin FFC and routes each to its own GMSL serializer board through a separate 50-pin FFC, so both cameras can be sent
over long GMSL links [S]. It also powers the camera board from one selected serializer board and exposes two QWIIC
I2C ports [S]. Success: both CSI streams arrive intact at the serializers and the camera board gets clean power [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Camera FFC | in | two 4-lane MIPI CSI-2 (CSI0, CSI1), I2C per camera, GPIO, power out | D-PHY up to ~1-1.5 Gb/s/lane [I], 100 Ω | 50-pin FFC (Würth 68715014022) | [S/B] |
| Serializer FFC 1, 2 | out | one 4-lane CSI-2 each, I2C, GPIO; 3.3 V and 5 V in from the serializer | 100 Ω | 2× 50-pin FFC | [S/B] |
| QWIIC ×2 | bidirectional | I2C for extra devices (one per camera bus) | 3.3 V | JST SH 4-pin | [S/B] |
| LEDs | out | power indication | — | 6 LEDs | [B] |

## 3. Power
- 5 V and 3.3 V arrive from each serializer board (5V_0/5V_1, 3V3_0/3V3_1) [B].
- Two TPS2117 power multiplexers select which serializer powers the camera board [S/B].
- AP62301 synchronous buck (~3 A) makes a local +3V3 / 3V3_FFC from 5 V [B/I]; confirm f_sw [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input | 50-pin FFC, two 4-lane CSI-2 (from OV5640 Dual Camera Board) | [S] |
| REQ-2 | Outputs | two 50-pin FFC, one 4-lane CSI-2 each, to GMSL serializer boards | [S] |
| REQ-3 | Power | camera board powered from a selectable serializer board | [S] |
| REQ-4 | Expansion | two QWIIC I2C connectors | [S] |

## 5. What we care about (in priority order)
1. MIPI CSI-2 lanes: 10 pairs per camera path, 100 Ω differential, matched within pair and lane-to-clock; no stubs;
   continuous ground reference [I].
2. Buck converter noise and its hot loop near the CSI lanes [I].
3. Power path selection: no back-feeding between the two serializer supplies [S/I].
4. I2C buses per camera with pull-ups [B].

## 6. Constraints
- Three FFC connectors: one input, two outputs labelled "GMSL SERIALIZER 1/2" on the board, positioned to match the
  mating boards' cables [B/I].

## 7. Parts
- Required or named by the source: 50-pin FFC connectors, QWIIC connectors [S].
- Used by the reference board (free to change): 3× Würth 68715014022 FFC, 2× TPS2117, AP62301, 2× JST SH [B].

## 8. Open questions and assumptions
- CSI lane rate used by the OV5640 cameras [A].
- Load current of the camera board [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 100.0 × 43.0 mm, 129 footprints, 127 nets; 48 resistors, 24 capacitors, 1 inductor, 2 diodes,
6 LEDs; silk "Rev. 01/2025" [B].
