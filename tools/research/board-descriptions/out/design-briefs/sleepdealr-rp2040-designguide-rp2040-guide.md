# RP2040 design-guide board: minimal RP2040 breakout with USB-C, flash and all GPIO on headers

Corpus id: `sleepdealr-rp2040-designguide-rp2040-guide` · Source: https://github.com/Sleepdealr/RP2040-designguide @ `a9afaa2ea5ee` (MIT) · Evidence: partial

## 1. Goal
A reference minimal RP2040 board that accompanies a design guide for people with some PCB experience: it shows the
essential support circuit (regulator, crystal, QSPI flash, USB) and brings every GPIO to headers [S/B]. Success: the
board enumerates over USB-C, boots from flash, and is cheap to assemble with JLC basic parts [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | both | USB 2.0 FS device + 5 V, CC pull-downs | 12 Mbit/s, 90 Ω | USB-C receptacle (USB 2.0) | [B] |
| GPIO0-29 | both | all RP2040 GPIO | 3.3 V | 3× 1x11 0.1 in headers | [B] |
| SWD | in | debug (optional) | 3.3 V | 1x05 header | [S/B] |
| Boot | in | USB_BOOT (QSPI CS low) | — | 2-pin header/button | [S/B] |

## 3. Power
- 5 V VBUS through XC6206 3.3 V LDO (200 mA, enough for the RP2040) [S].
- RP2040 internal regulator makes +1V1 for the core [B].
- USBLC6-2 ESD on the USB data lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2040 | [S] |
| REQ-2 | Regulator | XC6206 (not AMS1117: quiescent current, cap size, minimum load) | [S] |
| REQ-3 | Crystal | 12 MHz, 3225 package | [S] |
| REQ-4 | Flash | QSPI flash (W25Q128, 16 MB), last 4 KB used as emulated EEPROM | [S/B] |
| REQ-5 | Layers | 2 | [B] |

## 5. What we care about (in priority order)
1. QSPI flash bus (QSPI_CLK, SD0-SD3, CS) at up to ~133 MHz: short and direct, few vias [S/I].
2. 12 MHz crystal loop: short traces, load caps, no signals crossing [S/I].
3. Decoupling at every RP2040 supply pin (IOVDD, DVDD 1.1 V, ADC, USB) and the 1.1 V core regulator cap [S/I].
4. USB FS pair 90 Ω via ESD to the MCU with series resistors (27 Ω) [I].
5. Ground fill under the RP2040 QFN with the exposed pad stitched [S/I].

## 6. Constraints
- Two-layer, low-cost assembly with JLC basic parts [S/I].
- Headers along long edges for breadboard-style use [I].

## 7. Parts
- Required or named by the source: RP2040, XC6206 LDO, 12 MHz 3225 crystal (LCSC C9002) [S].
- Used by the reference board (free to change): W25Q128JVS flash, USBLC6-2SC6, HRO TYPE-C-31-M-12 [B].

## 8. Open questions and assumptions
- None beyond part availability [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 45.21 × 93.42 mm, 36 footprints, 58 nets; 7 resistors, 17 capacitors [B].
