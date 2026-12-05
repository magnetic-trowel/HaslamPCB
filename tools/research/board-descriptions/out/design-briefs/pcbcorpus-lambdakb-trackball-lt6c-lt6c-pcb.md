# LambdaKB LT6C: hand-solderable 6-button trackball (Ploopy Adept re-creation) with PMW3360 sensor

Corpus id: `pcbcorpus-lambdakb-trackball-lt6c-lt6c-pcb` · Source: https://github.com/lambdakb/trackball-lt6c @ `2328841de21d` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A DIY trackball kit that re-creates the Ploopy Adept with off-the-shelf parts that can be hand soldered, cheaper for
users outside Ploopy's shipping region [S]. A PMW3360 optical sensor tracks the ball, six buttons give clicks, and a
plug-in XIAO RP2040 module provides USB [S/B]. Success: accurate tracking, all six buttons, fits the (slightly
enlarged) Adept case, cheap JLCPCB fabrication [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | both | HID to host, 5 V power | USB FS | on the XIAO RP2040 module | [B] |
| Optical sensor | in | ball motion | SPI (MOSI, MISO, SCLK, NCS) up to ~2 MHz, MOTION interrupt | PMW3360 on board, lens under the ball | [B/I] |
| Buttons BTN1-6 | in | clicks | 3.3 V GPIO | Omron D2LS micro switches | [B] |

## 3. Power
- 5 V / 3.3 V from the XIAO RP2040; TPS76318 LDO makes +1V8 for the PMW3360 core; sensor I/O at 3.3 V [B/I].
- Sensor current up to ~25 mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensor | PMW3360 | [B] |
| REQ-2 | Buttons | 6 | [S] |
| REQ-3 | Assembly | off-the-shelf, hand-solderable parts | [S] |
| REQ-4 | PCB | FR4, 2 layers, 62 × 64.4 mm, 0.8 mm thick, 1 oz, tented vias, min via hole 0.3 mm | [S] |
| REQ-5 | Case | Ploopy Adept case, extended at the back for the controller | [S] |

## 5. What we care about (in priority order)
1. Mechanics: sensor and lens aligned to the ball cup and button switches aligned to the case's button plungers;
   positions fixed by the Adept case [S/I].
2. Sensor power: clean 1.8 V and 3.3 V with local decoupling (navigation accuracy depends on supply noise) [I].
3. SPI lines between XIAO and sensor short [I].

## 6. Constraints
- Board 62 × 64.4 mm, 0.8 mm thick, 2 layers, outline tolerance ±0.2 mm [S].
- Fits the modified Ploopy Adept case [S].
- Lead-free HASL or ENIG [S].

## 7. Parts
- Required or named by the source: off-the-shelf, hand-solderable parts; Ploopy Adept compatibility [S].
- Used by the reference board (free to change): XIAO RP2040, PMW3360DM-T2QU, TPS76318, 6× Omron D2LS [B].

## 8. Open questions and assumptions
- Sensor lens type (LM19-LSI assumed for PMW3360) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 62.0 × 66.4 mm (outline including tabs), 19 footprints, 28 nets; 2 resistors, 4 capacitors [B].
