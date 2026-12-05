# Dumptruck: FPGA-based flash and memory dumper with MCU supervisor and Ethernet

Corpus id: `azonenberg-dumptruck-main-pcb` · Source: https://github.com/azonenberg/dumptruck @ `cf9f1febba63` (BSD-3-Clause) · Evidence: partial

## 1. Goal
A lab instrument for reading out flash memories and similar devices: an FPGA drives a device under test (DUT) on
plug-in breakout boards at an adjustable I/O voltage, and an MCU supervises power and talks to the host [S/I]. Users
are hardware security researchers dumping chips [I]. Success: reliable high-speed reads of a DUT over a 50-signal GPIO
bus at a programmable VCCIO, data streamed to a host over Gigabit Ethernet or USB, all rails monitored [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DUT breakout connectors (4×) | bidirectional | DUT_GPIO0-49, DUT_VCCIO, DUT_VDD, I2C | programmable VCCIO (1.2-3.3 V class [I]), tens of MHz | Samtec BTE-040 high-speed board-to-board | [B] |
| Ethernet | bidirectional | 1000BASE-T | 4 MDI pairs, 100 Ω diff | RJ45 with magnetics (Bel Fuse 0826-1G1T-23-F) | [B] |
| USB-C | in/bidir | 5 V power (silk: 5 V 900 mA) and USB 2.0 | 90 Ω diff | USB-C receptacle | [B] |
| PMOD (2×) | bidirectional | FPGA and MCU expansion | 3.3 V | 2x6 right-angle | [B] |
| JTAG / Cortex debug (FPGA, MCU, supervisor) | in | programming/debug | 1.8 V (FPGA) and 3.3 V | Xilinx 14-pin, 1.27 mm 2x10 | [S/B] |
| Supervisor UART | bidirectional | console | 3.3 V | 1x3 header | [B] |
| LEDs, buttons | — | status and control | — | 11 LEDs, 2 switches | [B] |

## 3. Power
- Input: USB-C 5 V, 900 mA budget stated on silk [B].
- Rails: 1V0 (FPGA core), 1V2, 1V8, 2V5, 3V3, 3V3_SB (standby for the supervisor), analog A1V2/A2V5/D1V2 for the
  Ethernet PHY and PLL, DUT_VCCIO and DUT_VDD (programmable, switched per breakout) [B]. 8 inductors suggest several
  buck converters [I].
- DUT power switched by NCP45525 load switches; 12 INA230 monitors measure current on rails, with shunts [B]. The
  errata note the 1.0 V shunt lacked a copper fill and may droop under load [S].
- ESD: RCLAMP0514M arrays on interface lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | FPGA | Xilinx Spartan-7 XC7S100 in FGGA484 | [B] |
| REQ-2 | MCU | STM32H735 with external HyperRAM over OCTOSPI, FMC bus to the FPGA | [B] |
| REQ-3 | Supervisor | STM32L431 managing rails and FPGA configuration | [B/S] |
| REQ-4 | FPGA control levels | INIT_B, PROG_B, DONE and JTAG are 1.8 V; level-shift from 3.3 V parts | [S] |
| REQ-5 | DUT I/O | 50 GPIO with programmable VCCIO across 4 breakout connectors | [B] |
| REQ-6 | Per-rail current monitoring | INA230 on each switched rail | [B] |
| REQ-7 | Breakout I2C ID EEPROM addresses must not collide with the MAC EEPROM (0xA0) | use 0xA2 | [S] |

## 5. What we care about (in priority order)
1. Power integrity for the FPGA and MCU: 1.0 V core current of ~1-2 A [I] through a sense shunt; the shunt path must
   be low-resistance copper (stated errata) and Kelvin-sensed by its INA230 [S/I].
2. HyperRAM buses (FPGA and MCU): 8-bit DDR at ~166-200 MHz with differential clock and DQS; length-match DQ to DQS,
   50 Ω single-ended [B/I].
3. RGMII between FPGA and Ethernet PHY: 125 MHz DDR, TX and RX groups each matched to their clock [B/I].
4. Gigabit Ethernet MDI: four 100 Ω pairs to the magjack; PHY analog rails (A1V2, A2V5, PLL) quiet [B/I].
5. DUT GPIO bus: 50 signals to high-speed connectors with matched lengths and good ground return, voltage domain
   DUT_VCCIO switchable [B/I].
6. FMC parallel bus MCU to FPGA (address/data, ~100 MHz class) [B/I].
7. Current-sense accuracy: INA230 shunt lines differential and Kelvin [I].
8. Clocks: three 25 MHz oscillators (FPGA, MCU, PHY) kept clean and short [B].
9. Assembly: parts near connectors must leave room (errata: U33 too close to J10) [S].

## 6. Constraints
- Mounting: 4 screw holes and mechanical parts [B]; enclosure details not stated [A].
- Fine-pitch BGAs (FGGA484 1.0 mm, UFBGA176 0.65 mm, HyperRAM BGA) need a multilayer stackup [I].

## 7. Parts
- Required or named by the source: FPGA (INIT_B, PROG_B, DONE, 1.8 V config bank), STM32 supervisor with VCAP pins,
  MAC-address EEPROM [S].
- Used by the reference board (free to change): XC7S100-1FGGA484C, STM32H735, STM32L431, 2× S27KL/KS0642 HyperRAM,
  IS25WP256D QSPI flash, AT24MAC402, 12× INA230, 6× NCP45525, RCLAMP0514M, 74LVC1T45, 3× 25 MHz oscillators,
  Samtec BTE-040 connectors, Bel Fuse magjack, GCT USB4500 USB-C [B].

## 8. Open questions and assumptions
- Ethernet PHY part (not listed among ICs; may be in an unnamed footprint) [A].
- DUT VCCIO range and current per breakout [A].
- Whether 5 V at 900 mA covers worst-case FPGA + PHY + DUT load [A].

## 9. Reference board (withhold for a description-only test)
10 copper layers, 130.0 × 90.0 mm, 445 footprints, 618 nets; 110 resistors, 219 capacitors, 8 inductors, 11 LEDs;
silk "DUMPTRUCK v0.1b A. Zonenberg 2024-10-30", "USB PWR 5V 900 mA" [B].
