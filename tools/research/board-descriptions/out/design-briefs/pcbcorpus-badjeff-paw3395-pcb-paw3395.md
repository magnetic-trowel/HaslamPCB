# PAW3395 breakout: narrow optical mouse-sensor board for low-profile keyboards

Corpus id: `pcbcorpus-badjeff-paw3395-pcb-paw3395` · Source: https://github.com/badjeff/paw3395-pcb @ `b71e346fc04e` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A breakout for the PixArt PAW3395 (also PAW3950) high-performance optical mouse sensor, made as narrow as possible so
it can be mounted on its side, perpendicular to a low-profile keyboard, and read by ZMK firmware over SPI [S]. Users
are custom-keyboard builders adding a trackball or pointing device [I]. Success: the sensor tracks reliably with its
lens at the right height, at 3.3 V logic [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Signal header | bidirectional | SPI (SCLK, MOSI, MISO, nCS) and MOTION interrupt | 3.3 V logic only; SPI up to ~10 MHz [I] | 1×5 0.1" | [S/B] |
| Power header | in | VIN, GND | 3.3 V | 1×2 0.1" | [S/B] |

## 3. Power
- VIN 3.3 V for the sensor I/O; TLV74318 LDO makes +1V8 for the sensor core [B]. Sensor current tens of mA in
  tracking mode [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | PAW3395DM-T6QU, compatible with PAW3950DM-T5QU | [S] |
| REQ-2 | Logic level | 3.3 V only | [S] |
| REQ-3 | Board | 2 layers, 1.6 mm FR4, 15.5 × 28 mm | [S] |
| REQ-4 | Mounting | narrow outline for side mount on low-profile keyboards | [S] |

## 5. What we care about (in priority order)
1. Optics: sensor and lens geometry set the tracking surface distance; the lens mounting features in the PCB
   follow the PixArt reference (confirm from datasheet) [I].
2. Sensor supply decoupling: clean 1.8 V and 3.3 V at the sensor pins (laser/LED drive and image array) [I].
3. Short SPI and MOTION lines to the header [I].

## 6. Constraints
- 2 layers, 1.6 mm FR4, 15.5 × 28 mm outline [S].

## 7. Parts
- Required or named by the source: PAW3395 [S].
- Used by the reference board (free to change): TLV74318PDBV, 0.1" headers [B].

## 8. Open questions and assumptions
- Lens part and its PCB cut-out [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 15.45 × 28.0 mm, 18 footprints, 16 nets; 3 resistors, 11 capacitors; silk "PCB v1.0 BY badjeff" [B].
