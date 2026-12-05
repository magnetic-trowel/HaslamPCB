# Olimex RP2350pc: RP2350B all-in-one retro/RISC-V computer with HDMI/DVI, 4-port USB host and stereo audio

Corpus id: `olimex-rp2350pc-rp2350pc-rev-a` · Source: https://github.com/OLIMEX/RP2350pc @ `1eecb3a6cede` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small single-board computer built on the RP2350B microcontroller for retro-computer emulation and RISC-V
experiments [S]. A user plugs in a display (DVI over HDMI connector), USB keyboard/mouse/storage and speakers or
headphones and runs emulators from SD card [S/I]. Success: stable DVI output bit-banged by the RP2350 HSTX, four
working USB host ports, clean stereo audio, battery operation option [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power USB-C | in | 5 V supply (CC pull-downs) | 5 V, ~1-2 A [A] | USB-C | [B] |
| USB device (RP2350) | bidirectional | programming / device | USB 2.0 FS, 90 Ω | USB-C | [B/I] |
| USB host ×4 | bidirectional | keyboard, mouse, storage via FE1.1s hub | USB 2.0 FS/HS through hub, 90 Ω; 5 V switched with over-current flag | 2× dual-stacked USB-A (4 ports) | [S/B] |
| DVI/HDMI | out | TMDS D0-D2 + CK, plus HPD, CEC, DDC I2C, 5 V HDMI power | DVI ~252-370 Mb/s per lane [I], 100 Ω | HDMI-A | [S/B] |
| Audio | out | ES8311 codec headphone out (with detect) and PAM8003 stereo speaker amp | line/headphone; ~2-3 W speaker at 5 V [I] | 3.5 mm jack, 2× PH2.0 2-pin speaker connectors | [S/B] |
| microSD | bidirectional | storage, SPI1 | 3.3 V | microSD slot | [B] |
| UEXT | bidirectional | UART, I2C, SPI | 3.3 V | 2x5 UEXT | [S] |
| Battery | in/out | Li-ion cell, charged by TP4054 | 4.2 V, ~500 mA charge | JST connector [I] | [B] |
| SWD, BOOTSEL, RUN, user LED | in/out | debug, buttons | 3.3 V | header, buttons | [B] |

## 3. Power
- 5 V from USB-C; Li-ion battery charged by TP4054 (linear, 4.2 V) with MT3608 boost back to 5 V when on battery [B/I].
- TPS62A02 buck (~2.4 MHz class, confirm) 5 V to +3.3V; RP2350 internal switching regulator makes +1V1 core (needs
  its own inductor and VREG_AVDD filter) [B/I].
- CH217K current-limit switch for USB host 5 V with OVCUR# flag [B/I].
- Analog rails +3.3VA, +5VA, AMP_VDD separated for codec and amplifier; GNDA separate analog ground [B].
- PWR_SENS and BAT_SENS divider inputs to the ADC [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2350B | [S] |
| REQ-2 | Memory | 16 MB QSPI flash, 8 MB PSRAM | [S] |
| REQ-3 | USB host | 4 ports | [S] |
| REQ-4 | Display | DVI/HDMI output | [S] |
| REQ-5 | Audio | stereo codec and amplifier | [S] |
| REQ-6 | Expansion | UEXT connector | [S] |

## 5. What we care about (in priority order)
1. DVI/HDMI TMDS: four 100 Ω differential pairs from RP2350 HSTX pins to the HDMI connector, intra-pair matched,
   pair-to-pair skew small, solid ground reference [B/I].
2. QSPI flash and PSRAM: QSPI at up to ~133 MHz (PSRAM QMI_CS1), short traces, matched within the bus [B/I].
3. USB: hub upstream and four downstream 90 Ω pairs; 12 MHz crystals for RP2350 and hub [B/I].
4. Switching converters: RP2350 core regulator, TPS62A02 and MT3608 boost (~1.2 MHz) are noise sources; keep their
   hot loops tight and away from audio [I].
5. Audio: codec analog rails and GNDA kept separate from digital and speaker amp return; PAM8003 is a class-D amp
   (~250 kHz switching) with output current of ~1 A peak, keep outputs away from headphone path [B/I].
6. Battery path and charger heat: TP4054 dissipates up to ~0.5 W while charging [I].

## 6. Constraints
- Olimex board style with connectors on edges [I]; enclosure compatibility unknown [A].

## 7. Parts
- Required or named by the source: RP2350B, 16 MB flash, 8 MB PSRAM, audio codec and amplifier, UEXT [S].
- Used by the reference board (free to change): W25Q128JV flash, APS6404L PSRAM, FE1.1s USB hub, ES8311 codec,
  PAM8003 amp, TPS62A02 buck, MT3608 boost, TP4054 charger, CH217K power switch, 2× 12 MHz crystals, 2× dual USB-A, 2× USB-C, 2× PH2.0 speaker
  connectors, 2× 10-pin headers (UEXT and similar) [B].

## 8. Open questions and assumptions
- Battery capacity and runtime target [A]. Speaker power target [A].
- Whether the HDMI port must meet HDMI compliance or only DVI-over-HDMI [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 85.0 × 65.0 mm, 302 footprints, 214 nets; 106 resistors, 94 capacitors, 7 inductors, 9 diodes,
4 transistors; title "RP2350pc" rev A [B].
