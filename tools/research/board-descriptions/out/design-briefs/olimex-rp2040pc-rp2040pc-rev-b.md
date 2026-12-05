# Olimex RP2040pc: RP2040 all-in-one computer with HDMI, four USB hosts, stereo audio and LiPo battery

Corpus id: `olimex-rp2040pc-rp2040pc-rev-b` · Source: https://github.com/OLIMEX/RP2040pc @ `3d81895af984` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small self-contained computer based on the RP2040: it drives an HDMI monitor, takes USB keyboard, gamepads and
flash drives on four host ports, plays stereo audio and offers a UEXT expansion port [S]. Users are hobbyists,
emulator and retro-game fans [I]. Success: stable HDMI video and USB host operation from USB power or a battery [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| HDMI | out | DVI-compatible video from RP2040 PIO | 3 TMDS pairs + clock, ~250 Mbit/s [I], 100 Ω | HDMI type A | [S/B] |
| USB host ×4 | bidirectional | keyboards, gamepads, flash drives via hub | USB 2.0 FS devices, 90 Ω | 2× dual-stacked USB-A (4 ports) | [S/B] |
| USB device / power | in | 5 V power and programming | USB 2.0 FS | 2× USB-C receptacles (role of the second to confirm [A]) | [B] |
| Audio | out | stereo line/headphone from PWM (AUDIO-L/R) | filtered PWM; also two small on-board speakers (QMB-09B-03 class) | 5-pole 3.5 mm jack (PJ-3.5-365) | [S/B] |
| Battery | in | LiPo cell | 3.7 V nominal, charged to 4.2 V | 2-pin [A] | [B] |
| UEXT | bidirectional | I2C, SPI, UART | 3.3 V | UEXT 2×5 | [S/B] |
| Buttons, LEDs | in/out | BOOTSEL, RUN, power switch, 2 LEDs | — | — | [B] |

## 3. Power
- Sources: USB 5 V (VBUS_PWR) or LiPo battery (VBAT) [B].
- BL4054B 4.2 V linear charger from USB (charge current set by resistor, ~0.5 A class) [B/I].
- MT3608 boost (~1.2 MHz) from the battery to +5V for the USB host ports and HDMI 5 V [B/I].
- TPS62A02 synchronous buck (2 A, ~2.4 MHz) to +3.3V [B/I]; RP2040 internal LDO to +1V1 [I].
- CH217K current-limited switch for USB host VBUS with over-current flag [B].
- Battery and power sensing on GPIO28/29 ADC [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2040 | [S] |
| REQ-2 | USB host ports | 4 | [S] |
| REQ-3 | Video | HDMI | [S] |
| REQ-4 | Audio | stereo | [S] |
| REQ-5 | Expansion | UEXT | [S] |
| REQ-6 | Battery | LiPo with charger | [B] |

## 5. What we care about (in priority order)
1. HDMI TMDS pairs from RP2040 GPIOs: 100 Ω differential, matched within pairs [I].
2. USB hub (FE1.1s) upstream and four downstream pairs, 90 Ω; 12 MHz hub crystal [B/I].
3. Switching converters: boost and buck switch nodes near the audio PWM filter and HDMI; audio output needs a quiet
   reference [I].
4. Audio: PWM low-pass filtering into the jack; keep the filter away from the boost converter [I].
5. Battery path: charger dissipation (linear, up to ~1 W) and boost input current up to ~2 A peak [I].
6. QSPI flash (W25Q128) next to RP2040, short traces at ~133 MHz [I].

## 6. Constraints
- Olimex product, low-cost 4-layer assembly [B/I].

## 7. Parts
- Required or named by the source: RP2040 [S].
- Used by the reference board (free to change): W25Q128JVSIQ, FE1.1s hub, TPS62A02, MT3608, BL4054B-42, CH217K,
  12 MHz crystals ×2, 2× dual USB-A, 2× USB-C, PJ-3.5-365 audio jack, 2× QMB-09B-03 speakers [B].

## 8. Open questions and assumptions
- Battery capacity and charge current [A]. Battery connector type [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 80.0 × 65.0 mm, 174 footprints, 136 nets; title "RP2040pc" rev B, OLIMEX LTD; silk "4 Layers PCB
Dimensions: 80.00x65.00mm" [B].
