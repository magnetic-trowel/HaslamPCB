# PMW3610 breakout: narrow low-power optical mouse sensor board for keyboard trackballs

Corpus id: `pcbcorpus-badjeff-pmw3610-pcb-pmw3610-pcb` · Source: https://github.com/badjeff/pmw3610-pcb @ `b6f9f8fc26e2` (CERN-OHL-P-2.0) · Evidence: rich

## 1. Goal
A breakout for the PixArt PMW3610DM-SUDU low-power mouse sensor, made as narrow as possible so it can be side-mounted
in low-profile keyboards with a trackball, driven by the ZMK pmw3610 driver [S]. Success: sensor tracks reliably at
3.3 V I/O, fits the narrow mounting [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Sensor bus | bidirectional | 3-wire SPI (SCLK, SDIO, nCS) and MOTION interrupt | 3.3 V logic only | 1x4 2.54 mm header | [S/B] |
| Power | in | VIN, GND | 3.3 V | 1x2 2.54 mm header | [S/B] |

## 3. Power
- VIN 3.3 V; TLV74318 LDO makes +1V8 for the sensor core [B]. Low power (mA level) [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | PixArt PMW3610DM-SUDU | [S] |
| REQ-2 | Logic level | 3.3 V only | [S] |
| REQ-3 | Board | 2 layers, 1.6 mm, 15.5 × 30 mm | [S] |

## 5. What we care about (in priority order)
1. Mechanics: narrow outline and sensor/lens position fixed for side mounting [S].
2. Sensor supply decoupling at the PMW3610 (several capacitors listed) [B/I].

## 6. Constraints
- 2 layers, 1.6 mm thick, 15.5 × 30 mm overall [S].

## 7. Parts
- Required or named by the source: PMW3610DM-SUDU [S].
- Used by the reference board (free to change): TLV74318 LDO, 10 capacitors, 1 resistor [B].

## 8. Open questions and assumptions
- Based on siderakb/pmw3610-pcb schematic [S].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 15.45 × 29.92 mm, 15 footprints, 15 nets [B].
