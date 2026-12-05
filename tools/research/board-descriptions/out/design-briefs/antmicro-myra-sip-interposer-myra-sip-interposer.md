# Antmicro Myra SiP interposer: 11.4 mm system-in-package substrate with STM32G4, FRAM and USB-UART

Corpus id: `antmicro-myra-sip-interposer-myra-sip-interposer` · Source: https://github.com/antmicro/myra-sip-interposer @ `ceee229f78ca` (Apache-2.0) · Evidence: partial

## 1. Goal
A tiny interposer that forms the substrate of the Myra system-in-package: a microcontroller, FRAM and a USB-UART
bridge packed into one 11.4 × 11.4 mm module that a baseboard (e.g. an environment-sensor baseboard) solders down
like a single chip [S]. Success: the module exposes USB, two I2C, SPI and GPIO through a ball/land grid and runs
from 5 V USB power or battery backup [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | USB 2.0 FS to FT231X and to MCU (USB_D, USB_MCU) | 12 Mb/s, 90 Ω | module lands | [S/B] |
| VBUS / +5V | in | power from baseboard | 5 V | module lands | [B] |
| +BATT | in | backup supply (RTC) | coin cell ~3 V [I] | module lands | [B] |
| I2C1, I2C2 | bidirectional | sensors | 3.3 V, ≤ 1 MHz | module lands | [S/B] |
| SPI2 + CS2/CS3 | bidirectional | external SPI | 3.3 V | module lands | [S/B] |
| GPIO PC10-12 | bidirectional | 3 GPIO | 3.3 V | module lands | [S/B] |
| SWD/JTAG, NRST | in | debug | 3.3 V | module lands | [B] |

## 3. Power
- 5 V from the baseboard, LDO (NCP177, 3.3 V, ~500 mA class) to +3V3 for MCU, FRAM and FT231X [B/I].
- +BATT feeds the MCU backup domain (VBAT) for the 32.768 kHz RTC [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module size | 11.4 × 11.4 mm | [S] |
| REQ-2 | MCU | STM32G491REI6 (BGA) | [S] |
| REQ-3 | Memory | 128 kB FRAM (SPI) | [S] |
| REQ-4 | USB-UART | FT231XQ | [S] |
| REQ-5 | Interfaces | USB, 2× I2C, SPI, 3 GPIO | [S] |

## 5. What we care about (in priority order)
1. Density: two BGAs/WLPs plus QFN on an 11.4 mm square; fanout of fine-pitch WLP and BGA is the routing limit [S/I].
2. Clocks: 8 MHz oscillator and 32.768 kHz resonator close to the MCU; the 32 kHz loop is high-impedance and noise
   sensitive [B/I].
3. Decoupling of MCU and FT231X supplies, LDO stability capacitors [I].
4. USB FS pairs: 90 Ω differential, short [I].

## 6. Constraints
- Outline fixed at 11.4 × 11.4 mm; the bottom land pattern must match the custom Myra footprint used by the baseboard
  (mirrored pattern) [S/B].
- Fine-pitch BGA/WLP assembly; HDI-like via sizes likely needed [I].

## 7. Parts
- Required or named by the source: STM32G491REI6, 128 kB FRAM, FT231XQ [S].
- Used by the reference board (free to change): MB85RS1MT WLP FRAM, NCP177 3.3 V LDO, ECS 8 MHz oscillator, ECX-1210
  32.768 kHz resonator [B].

## 8. Open questions and assumptions
- Land grid pitch and pin assignment of the module footprint [A].
- Current budget on +3V3 (MCU + FT231X ~50 mA typical) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 11.4 × 11.4 mm, 32 footprints, 81 nets; 5 resistors, 18 capacitors; title "Myra SiP Interposer"
rev 1.0.0 [B].
