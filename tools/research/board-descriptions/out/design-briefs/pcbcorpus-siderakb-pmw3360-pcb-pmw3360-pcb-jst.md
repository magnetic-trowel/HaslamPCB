# PMW3360 PCB (JST GH): optical mouse-sensor breakout for trackballs and DIY mice

Corpus id: `pcbcorpus-siderakb-pmw3360-pcb-pmw3360-pcb-jst` · Source: https://github.com/siderakb/pmw3360-pcb @ `cd8874d863a4` (CERN-OHL-P-2.0) · Evidence: rich

## 1. Goal
A small breakout for the PixArt PMW3360DM-T2QU optical motion sensor, used in DIY trackballs, mice and keyboards with
pointing devices [S/I]. It works at 3.3 V or 1.8 V logic via a jumper-selected supply configuration and connects to
the host MCU over SPI through a JST GH cable [S]. Success: the sensor tracks reliably with the LM19-LSI lens at the
correct height, from a 1.8-5.5 V supply [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host cable | bidirectional | VIN, GND, SPI (SCLK, MOSI, MISO, CS), MOTION, RESET | SPI up to 2 MHz [I]; VIO 1.8-3.6 V | JST GH 1.25 mm 8-pin, horizontal | [S/B] |

## 3. Power
- Three configurations by jumper JP1 [S]:
  - 3.3 V: VIN 3.3 V (max 3.6 V), VIO = VIN, LDO makes VDD.
  - 1.8 V with LDO: VIN from VDD + 0.2 V to 5.5 V, VIO = VDD.
  - 1.8 V without LDO: VIN 1.8 V (max 2.1 V), VIO = VDD = VIN; LDO parts omitted.
- VDD range 1.8-2.1 V (LDO output); VIO VDD-3.6 V [S].
- LDO TLV74318 (1.8 V, 300 mA) [B].
- Sensor current ~20-30 mA typ while tracking [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | PMW3360DM-T2QU | [S] |
| REQ-2 | Lens | LM19-LSI | [S] |
| REQ-3 | Logic levels | 1.8 V or 3.3 V, jumper-selected | [S] |
| REQ-4 | Connector (this edition) | JST GH 1.25 mm | [S] |
| REQ-5 | Passives | 0603 | [S] |
| REQ-6 | Optional RESET pull-up | R1, DNI by default | [S] |

## 5. What we care about (in priority order)
1. Optical/mechanical: the sensor and lens fix the sensor's aperture, lens clip holes and the distance to the
   tracking surface; the sensor sits in a board cutout per the PixArt/lens drawing [S/I].
2. Sensor supply decoupling on VDD and VIO per datasheet, close to the pins [I].
3. SPI lines and MOTION interrupt to the connector [B].

## 6. Constraints
- Board shape and lens-mount holes follow the LM19-LSI lens footprint [S/I].
- Connector variants (pin header, FFC, JST GH) change board size; this is the JST GH edition [S].

## 7. Parts
- Required or named by the source: PMW3360DM-T2QU, LM19-LSI lens, LDO (U2), JST GH connector, jumper JP1 [S].
- Used by the reference board (free to change): TLV74318PDBVR, JST SM08B-GHS-TB, 4 resistors, 5 capacitors [B].

## 8. Open questions and assumptions
- LDO options list in the source is truncated in the packet [S/A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 27.0 × 28.0 mm, 20 footprints, 18 nets; title "PMW3360 PCB" rev J.1, SideraKB [B].
