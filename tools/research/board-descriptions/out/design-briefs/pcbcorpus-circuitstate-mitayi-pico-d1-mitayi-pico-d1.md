# Mitayi-Pico-D1: Pico-sized RP2040 development board

Corpus id: `pcbcorpus-circuitstate-mitayi-pico-d1-mitayi-pico-d1` · Source: https://github.com/CIRCUITSTATE/Mitayi-Pico-D1 @ `8411224b5795` (MIT) · Evidence: rich

## 1. Goal
A general-purpose RP2040 development board modelled on the Raspberry Pi Pico with practical improvements: USB-C, a
better 500 mA LDO, a reset button, a reusable BOOTSEL button and an expansion connector [S]. Makers and students use it
on breadboards [I]. Success: same size and nearly the same mounting holes as the Pico, all GPIOs broken out, easy to
assemble with 0402 or larger parts [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | power and USB 2.0 FS | 12 Mbit/s, 90 Ω, 5 V | HRO TYPE-C-31-M-12 | [S/B] |
| USB solder pads | bidirectional | VBUS, D+, D−, GND | same | pads | [S] |
| Pin rows (2× 20) | bidirectional | all RP2040 GPIOs, power | 3.3 V | 2.54 mm | [S] |
| EXP8 | bidirectional | SPI, UART, I2C | 3.3 V | 2x4 2.54 mm | [S] |
| SWD | in | debug | 3.3 V | 1x3 2.54 mm | [S] |
| Buttons, LEDs | — | RESET, BOOTSEL (usable as GPIO); power LED, debug LED (solder jumper) | — | — | [S] |

## 3. Power
- VBUS 5 V from USB-C to VSYS (diode-OR with external VSYS input [I]) [B]; MIC5219 LDO, 3.3 V 500 mA, enable V_EN
  [S/B]; RP2040 internal 1.1 V core regulator [B]. AREF for ADC [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2040 | [S] |
| REQ-2 | Flash | up to 16 MB, SOIC-8 | [S] |
| REQ-3 | Regulator | MIC5219 3.3 V, 500 mA | [S] |
| REQ-4 | Size | 21 × 51 mm, mounting holes nearly as Pico | [S] |
| REQ-5 | Board | 2 layers, 1 mm thick | [S] |
| REQ-6 | Parts | 0402 or larger | [S] |
| REQ-7 | Pinout | not Pico-compatible; all GPIO broken out | [S] |

## 5. What we care about (in priority order)
1. QSPI flash: ~133 MHz bus, short and direct between RP2040 and the SOIC-8, with ground return on two layers [I].
2. 12 MHz crystal: load caps and short traces, away from QSPI and USB [I].
3. USB pair 90 Ω (hard on 1 mm two-layer board: width/gap from stackup), short to the connector [I].
4. Decoupling of RP2040 IOVDD/DVDD and the 1.1 V core regulator [I].
5. ADC: AREF filtered and quiet [B/I].

## 6. Constraints
- 21 × 51 mm outline with Pico-like mounting hole positions; 2 layers, 1.0 mm thickness [S].
- Two 20-pin rows at the long edges, USB-C at a short edge [S/I].

## 7. Parts
- Required or named by the source: RP2040, MIC5219-3.3, SOIC-8 QSPI flash, USB-C [S].
- Used by the reference board (free to change): W25Q32JV, 12 MHz crystal, HRO TYPE-C-31-M-12, CK UK-B0273 switches [B].

## 8. Open questions and assumptions
- VSYS input protection (Schottky OR) value [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 51.0 × 21.0 mm, 75 footprints, 63 nets; 11 resistors, 18 capacitors, 1 diode, 2 LEDs [B].
