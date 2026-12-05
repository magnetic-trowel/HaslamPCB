# PAW3222 breakout: narrow optical mouse-sensor board for side-mounting in low-profile keyboards

Corpus id: `pcbcorpus-badjeff-paw3222-pcb-paw3222` · Source: https://github.com/badjeff/paw3222-pcb @ `9eb332d49a13` (CERN-OHL-P-2.0) · Evidence: rich

## 1. Goal
A tiny breakout for the PixArt PAW3222 low-power mouse sensor, made as narrow as possible so it can be mounted
sideways, perpendicular to a low-profile keyboard PCB, e.g. as a trackball or pointing sensor driven by a small
controller such as a Seeed XIAO BLE [S]. Success: sensor works at 3.3 V over its 3-wire serial interface with the
correct lens/optical geometry [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host | bidirectional | VCC 3.3 V, GND, SCLK, SDIO, NCS, MOTION | 3.3 V only; serial clock ≤ ~1 MHz [I] | 1x6 1.27 mm header | [S/B] |

## 3. Power
3.3 V only from the host [S]; sensor draws a few mA [I]. Decoupling capacitors and an LED drive path (diode is the
illumination LED) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | PixArt PAW3222 | [S] |
| REQ-2 | Supply | 3.3 V only | [S] |
| REQ-3 | Size | 7.75 × 12.53 mm, as narrow as possible | [S] |
| REQ-4 | Layers / thickness | 2 layers, 1.6 or 1.2 mm FR4 | [S] |

## 5. What we care about (in priority order)
1. Mechanics and optics: sensor aperture, lens and illumination LED geometry fixed by the sensor datasheet; the
   narrow outline is the main requirement [S/I].
2. Decoupling at the sensor supply pins [I].

## 6. Constraints
- Outline 7.75 × 12.53 mm; header along one end for perpendicular mounting [S/B].

## 7. Parts
- Required or named by the source: PAW3222LU-TJDU [S].
- Used by the reference board (free to change): 1.27 mm 6-pin header, 1 resistor, 3 capacitors, 1 LED [B].

## 8. Open questions and assumptions
- Board file names the footprint PAW3220LU (same family) [B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 7.75 × 12.53 mm, 7 footprints, 9 nets [B].
