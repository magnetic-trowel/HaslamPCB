# PMW3610 breakout: low-power optical mouse-sensor board for trackballs and mice

Corpus id: `pcbcorpus-siderakb-pmw3610-pcb-pmw3610-pcb` · Source: https://github.com/siderakb/pmw3610-pcb @ `02658835a74c` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A breakout for the PixArt PMW3610DM-SUDU low-power optical navigation sensor, used to build wireless mice and
trackballs (for example with ZMK keyboard firmware) [S]. It works at 1.8 V or 3.3 V logic and connects by either a
0.1" pin header or a 0.5 mm FPC cable [S]. Success: the sensor tracks reliably with its optical centre at the board
centre, at low power [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host (header) | bidirectional / power in | VIN, GND, 3-wire SPI (SCLK, SDIO, nCS), MOTION, nRESET | 1.8 or 3.3 V I/O; ~1 MHz SPI [I] | 1x7 2.54 mm header | [S/B] |
| Host (FPC) | same | same signals | same | 8-pin 0.5 mm FPC | [S/B] |

## 3. Power
- VIN from the host; TLV74318 LDO makes the sensor's 1.8 V core [B].
- Jumper JP1 selects VDDIO = VIN or VDDIO = 1.8 V [B]. Sensor current is a few mA when tracking, µA in sleep [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | PixArt PMW3610DM-SUDU | [S] |
| REQ-2 | I/O voltage | 1.8 V or 3.3 V | [S] |
| REQ-3 | Connectors | 2.54 mm header and 0.5 mm FPC/FFC | [S] |
| REQ-4 | Optics | sensor optical centre at the PCB centre | [S] |
| REQ-5 | Firmware | ZMK-compatible | [S] |

## 5. What we care about (in priority order)
1. Mechanics and optics: sensor centred on the board with its lens and aperture clearance; the sensor sits on the
   side facing the tracking surface [S/I].
2. Decoupling of the sensor's supplies (LED driver pulses) and the LDO [B/I].

## 6. Constraints
- Optical centre at board centre [S].

## 7. Parts
- Required or named by the source: PMW3610DM-SUDU [S].
- Used by the reference board: TLV74318 LDO, AFC01 8-pin FPC connector, 1x7 header, 10 capacitors [B].

## 8. Open questions and assumptions
- Lens model and its mounting holes [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 23.5 × 31.5 mm, 24 footprints, 20 nets; 1 resistor, 10 capacitors [B].
