# Xerxes Pi Rev 2: compact Raspberry Pi CM4/CM5 carrier with PoE+, M.2 and Gigabit Ethernet

Corpus id: `rapidanalysis-xerxes-xerxes` · Source: https://github.com/rapidanalysis/xerxes @ `43abf5730d09` (Apache-2.0) · Evidence: rich

## 1. Goal
A small carrier board for the Raspberry Pi Compute Module 4 or 5, for prototyping and for embedding in products [S].
It provides USB-C power and data, Gigabit Ethernet with PoE+, microSD, an M.2 M-key slot with its own regulated
supply, debug UART, Qwiic I2C and a fan header [S]. Success: boots CM4 and CM5 (eMMC and Lite) from USB-C, an
external input or PoE+, with working NVMe and Gigabit Ethernet [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CM4/CM5 | bidirectional | module: GPIO rail and high-speed rail | — | 2× Hirose 100-pin 0.4 mm (DF40C-100DS) | [S/B] |
| USB-C | bidirectional | 5 V power and USB 2.0 data | 480 Mbit/s, 90 Ω | USB-C (USB 2.0) | [S/B] |
| Ethernet | bidirectional | 1000BASE-T + PoE+ (802.3at) | 100 Ω MDI pairs, up to 25.5 W PD | MagJack RJ45 | [S/B] |
| External power | in | 5 V [A] | — | connector | [S] |
| M.2 M-key | bidirectional | PCIe x1 (NVMe) + REFCLK | Gen2/3, 85 Ω | M.2 socket | [S] |
| microSD | bidirectional | SD for Lite modules | up to 50-100 MHz | Molex 503398 | [S] |
| HDMI, MIPI CSI/DSI (DPHY), I2S | out/in | breakouts via FPC/connector [A] | 100 Ω pairs | nets present | [B] |
| UART debug, Qwiic I2C, fan (PWM, tach), boot jumper, LEDs | — | — | 3.3 V / 5 V fan | JST SH, 2.54 mm headers | [S/B] |

## 3. Power
- Inputs: USB-C 5 V, external input, or PoE+ module output (PoE_5V); combined to CM5_5V [S/B].
- PoE+ PD module (DP5405 class) from the magjack centre taps (TR0-3_TAP), isolated 5 V output [B/I].
- AP3441 synchronous buck (2 A class, ~1.5 MHz [I]) makes the M.2 3.3 V rail; RT9742 load switch [B].
- SD card power switched (SD_PWR) [B]. ESD arrays (CDDFN10-3324P) on Ethernet [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | CM4 and CM5, dual Hirose 100-pin | [S] |
| REQ-2 | Ethernet | Gigabit, ESD protected | [S] |
| REQ-3 | PoE | integrated PoE+ (IEEE 802.3at) | [S] |
| REQ-4 | NVMe | M.2 M-key with onboard regulated supply | [S] |
| REQ-5 | Storage | microSD for Lite modules; boot-mode jumper for eMMC | [S] |
| REQ-6 | Misc | UART header, Qwiic, fan header, power/status LEDs | [S] |

## 5. What we care about (in priority order)
1. High-speed pairs from the CM connectors: PCIe TX/RX and REFCLK (85 Ω), Ethernet MDI (100 Ω), USB 2.0 (90 Ω), plus
   HDMI and MIPI DPHY if broken out (100 Ω); matched within pair, continuous ground reference [B/I].
2. PoE: 37-57 V on the magjack centre taps and PD input; clearance and isolation from the low-voltage side per
   802.3 (1500 V isolation in the module/magjack) [I].
3. M.2 3.3 V buck: up to ~2-3 A NVMe peaks; hot loop compact, switch node away from PCIe and SD lines [I].
4. Power path: 5 V for CM5 at up to 5 A, low-resistance copper from inputs to module [I].
5. SD bus matched to clock; 32.768 kHz crystal short [B/I].

## 6. Constraints
- Compact elongated board; CM module mounting holes per the CM4/CM5 datasheet [S/I].

## 7. Parts
- Required or named by the source: Hirose 100-pin connectors, PoE+ module, M.2 M-key, microSD, Qwiic [S].
- Used by the reference board (free to change): CM5 module footprint with 2× Hirose DF40C-100DS (GPIO and high-speed
  rails), DP5405, AP3441, RT9742, 74LVC1G07, CDDFN10-3324P, MagJack, GCT
  USB4205 USB-C, Molex 503398 microSD, JST SH connectors [B].

## 8. Open questions and assumptions
- External power input voltage and connector [A].
- Whether HDMI/MIPI pairs leave the board (nets exist, no matching connector in the parts list) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 120.0 × 40.0 mm, 58 footprints, 209 nets; 15 resistors, 13 capacitors, 1 inductor, 3 diodes,
3 LEDs [B].
