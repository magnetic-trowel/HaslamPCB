# Tux Keychain: Tux-shaped keychain PCB that runs embedded Linux on an Allwinner F1C100s

Corpus id: `electron271-tuxkeychain-tuxkeychain` · Source: https://github.com/electron271/tuxkeychain @ `b04b8d2f5e35` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A novelty keychain board in the shape of Tux the Linux penguin that boots embedded Linux on an Allwinner F1C100s
(ARM9 with built-in 32 MB DDR) from SPI flash, powered and accessed over USB [S/B]. The gold ENIG finish is part of
the look [S]. Success: boots Linux, enumerates as a USB device (gadget/FEL), fits the keychain shape [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | power and USB gadget / FEL boot | USB 2.0 HS 480 Mb/s, 90 Ω; 5 V ~200-300 mA [I] | USB connector (Amphenol 10104111 micro-B) | [B] |
| UART | bidirectional | Linux console | 3.3 V | 1x4 header | [B] |
| Expansion | bidirectional | SPI1, I2C, SD0 (shared JTAG), TV out, audio (HPL/HPR, MIC) | 3.3 V | 15-pin 0.5 mm FPC | [B] |
| Solder pads | — | extra signals | — | pads | [B] |
| Buttons | in | FEL (boot mode), RESET | — | 2 tactile | [B] |
| LED | out | status | — | 1 LED | [B] |

## 3. Power
5 V VBUS; three TLV767 LDOs make +3V3 (I/O), +2V6 (DDR inside the SoC), +1V1 (core) [B/I]. Core and DDR currents
~100-200 mA each [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Shape | Tux keychain outline | [S] |
| REQ-2 | SoC | Allwinner F1C100s, running Linux | [S] |
| REQ-3 | PCB | 4 layers to fit the form factor, ENIG finish | [S] |
| REQ-4 | Assembly | JLCPCB assembly, LCSC parts | [S] |

## 5. What we care about (in priority order)
1. SoC power: three LDO rails into a 0.4 mm QFN-88; decoupling on each; LDO dissipation (5 V to 1.1 V drops ~0.8 W
   at 200 mA) heats a small board [I].
2. USB 2.0 HS pair: 90 Ω differential from connector to SoC [B/I].
3. 24 MHz crystal for the SoC, short and guarded [B].
4. SPI flash (boot), short clock trace [I].
5. Fitting everything inside the non-rectangular Tux outline with a keyring hole [S/I].

## 6. Constraints
- Outline is the Tux silhouette [S]; ENIG finish [S]; JLCPCB assembly service [S].
- Upstream says 4 layers; the board file has 6 copper layers [S/B].

## 7. Parts
- Required or named by the source: Allwinner F1C100s [S].
- Used by the reference board (free to change): 3× TLV76701 LDOs, W25Q128JV flash, 24 MHz crystal, Amphenol
  10104111 USB connector, 15-pin FPC, B3U switches [B].

## 8. Open questions and assumptions
- Upstream says prototype stage, changes likely [S]. Layer count in source text (4) differs from the file (6) [B].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 50.0 × 60.0 mm, 56 footprints, 76 nets; 12 resistors, 19 capacitors [B].
