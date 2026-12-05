# Olimex Neo6502pc CPU board: real W65C02 retro computer with RP2040 companion, HDMI and USB host

Corpus id: `olimex-neo6502pc-neo6502pc-cpu-rev-b` · Source: https://github.com/OLIMEX/Neo6502pc @ `dff6447ad936` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
The CPU board of an all-in-one modern retro computer built around a real 6502 processor [S]. An RP2040 sits on the
6502 bus and provides memory emulation, video (HDMI), sound and USB host for keyboard, mouse, gamepads and flash
drives [S/I]. The complete product adds an LCD with touch panel and a LiPo battery [S]. Users are retro-computing
hobbyists and learners [I]. Success: the 6502 runs from RP2040-served memory, with stable HDMI picture and working
USB devices [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| HDMI | out | DVI-compatible video from RP2040 PIO | 3 TMDS pairs + clock, ~250 Mbit/s per lane [I], 100 Ω | HDMI type A or cable (silk "HDMI Cable") | [S/B] |
| USB host ports | bidirectional | keyboard, mouse, gamepads, flash drive via 4-port hub | USB 2.0 full speed through a HS hub, 90 Ω | 4× SMT USB-A receptacles | [S/B] |
| USB device / power | in | 5 V power and RP2040 programming | USB 2.0 FS | USB connector [A] | [B/I] |
| UEXT | bidirectional | I2C, SPI, UART expansion | 3.3 V | UEXT 2×5 | [B] |
| 6502 bus header | bidirectional | address, data, control (IRQB, NMIB, RDY, PHI2) for expansion | 3.3 V CMOS | pin header [A] | [B] |
| Speaker/buzzer | out | audio | PWM | — | [B] |
| SWD | in | RP2040 debug | 3.3 V | pads/header | [B] |

## 3. Power
- 5 V from USB (+5V_USB) or from the base board with battery [B/I]; CH217K current-limited switch feeds the USB host
  ports (+5V_USB_HOST, OVCUR#, PWREN#) [B].
- +3.3V rail for the 6502 (W65C02S runs at 3.3 V) and RP2040 IO; +1V1 RP2040 core from its internal regulator [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | CPU | real 65C02 (W65C02S) | [S/B] |
| REQ-2 | Companion | RP2040 handling memory, video, USB | [S/B] |
| REQ-3 | Video | HDMI output | [S] |
| REQ-4 | USB host | flash drive, keyboard, mouse, gamepads | [S] |
| REQ-5 | Expansion | UEXT | [B] |

## 5. What we care about (in priority order)
1. 6502 bus timing: the RP2040 must answer 6502 bus cycles in time (A0-A15, D0-D7 through 74LVC245 buffers,
   PHI2 clock driven by RP2040); short, even bus routing to keep skew low at several MHz [I].
2. HDMI TMDS pairs from RP2040 GPIOs: 100 Ω differential, matched within pairs, series resistors near the RP2040 [I].
3. USB 2.0 hub: upstream and four downstream pairs at 90 Ω; CH334S hub runs high speed upstream [B/I].
4. Crystals: two 12 MHz crystals (RP2040, hub) with load capacitors [B].
5. USB host VBUS current limiting and over-current reporting [B].

## 6. Constraints
- Board shape fits the Neo6502pc enclosure with LCD and battery [S/I]. Olimex house style, low-cost assembly [I].

## 7. Parts
- Required or named by the source: real 6502 processor [S].
- Used by the reference board (free to change): W65C02S6TQG-14 (TQFP44), RP2040, ZD25Q16 SPI flash, CH334S USB hub,
  CH217K power switch, 74LVC245 ×3, 12 MHz crystals ×2, 4× SMT USB-A receptacles [B].

## 8. Open questions and assumptions
- 6502 clock frequency (likely several MHz) [A]. How the board connects to the LCD/battery base board [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 54.0 × 124.0 mm, 133 footprints, 154 nets; title "Neo6502PC-CPU" rev B, OLIMEX LTD [B].
