# System76 Thelio Io: desktop chassis I/O board for fan control, power button and drive bay

Corpus id: `system76-thelio-io-hardware-thelio-io` · Source: https://github.com/system76/thelio-io-hardware @ `91814370002f` (GPL-3.0-only) · Evidence: partial

## 1. Goal
An internal board for the System76 Thelio desktop that runs open-source firmware to control the case fans and
relay the power button between front panel and motherboard [S]. The upstream text also describes a 4-drive SATA
backplane with an ATmega32U4 [S], but this board revision carries an RP2040 with QSPI flash and no SATA
connectors in its parts list [B], so the brief targets the fan/power-button controller function [I]. Success: the
host reads fan tachometers and sets fan PWM over USB, and the power button keeps working even without firmware [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power in | in | 12 V from PSU | +12V, a few A for fans [A] | 4-pin floppy-style (Berg) power header, TE 171825-4 | [S/B] |
| USB header | bidirectional | host control, firmware update (DFU/UF2) | USB 2.0 FS 90 Ω | male motherboard USB header | [S/B] |
| Fan outputs ×4 | out | 4-pin PWM fans (PWM0-3, TACH0-3) | 12 V, 25 kHz PWM, open-drain tach | 4-pin fan headers (Molex 47053, five in all incl. the motherboard input) | [S/B] |
| CPU fan input from motherboard | in | PWMIN, TACH0_MB | 25 kHz PWM | 4-pin | [S/B] |
| Motherboard power button in | in | PB from motherboard | — | 4-pin | [S] |
| Front-panel power button out | out | power button switch, LED (PLED) | — | 4-pin | [S/B] |
| SWD | in | debug | 3.3 V | 1x4 header | [B] |

## 3. Power
- +12V input for fans [B]; LP5907 LDO to +3V3 for the RP2040 (VCORE from its internal regulator) [B/I].
- Signal relay (Omron G6K, 5 V coil) passes the power button so it works with the MCU unpowered [B/I].
- MOSFET/BJT stages (14 transistors) drive fan PWM, tach level shift and relay [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fan control | intake fan, CPU fan input passed to two CPU fans (Y) | [S] |
| REQ-2 | Power button relay between motherboard and front panel | 4-pin each | [S] |
| REQ-3 | Reprogrammable over USB | DFU | [S] |
| REQ-4 | Open-source firmware | — | [S] |

## 5. What we care about (in priority order)
1. 12 V fan currents (up to ~1-2 A per fan [A]) through the fan headers; wide copper and ground return [I].
2. Fan PWM (25 kHz) and tach signals are 12 V/5 V class open-drain; level shifting to 3.3 V MCU inputs [I].
3. RP2040 support: 12 MHz crystal, QSPI flash routed short, 1.1 V core decoupling [B/I].
4. USB FS pair (90 Ω) from the header [B].

## 6. Constraints
- Long narrow board that fits a slot in the Thelio chassis; connector positions set by the case [I].

## 7. Parts
- Required or named by the source: ATmega32U4 is named, but the board uses RP2040 [S/B].
- Used by the reference board (free to change): RP2040, W25Q16JV, LP5907-3.3, 12 MHz crystal, Omron G6K-2F-Y relay,
  Molex SL 4-pin connectors, 5× Molex 47053 fan headers, 2× Molex 22-28-4040 4-pin headers (power button), TE
  171825-4 floppy power header [B].

## 8. Open questions and assumptions
- Upstream text describes an older SATA-backplane revision; drive connectors are absent here [B/A].
- Fan current budget [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 96.0 × 28.0 mm, 78 footprints, 73 nets; 29 resistors, 12 capacitors, 1 diode, 1 LED,
14 transistors; silk "MOTHERBOARD FAN INPUT", "GPU FAN" [B].
