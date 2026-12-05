# Dual-button doorbell: ESP32 Wi-Fi doorbell with WAV playback, class-D amplifier, RTC and relay

Corpus id: `pcbcorpus-espena-dual-button-doorbell-door-bell` · Source: https://github.com/espena/dual-button-doorbell @ `f5ea69f89066` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A smart doorbell for two doors/buttons: each button plays its own WAV sound from SD through a 3.2 W class-D amplifier
into a 4 Ω speaker, with LED indicators, scheduled sounds and silent night mode, MQTT smart-home messages over Wi-Fi,
NTP-synced battery-backed clock, and a relay to also ring an existing bell [S]. It runs from an existing doorbell
transformer (AC) or a DC supply [S]. Success: reliable button detection, loud clean sound, correct schedules after
power loss [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power | in | AC or DC from doorbell supply (+VDC after rectifier) | ~8-24 V AC/DC [A] | Phoenix PT 3.5 mm 2-pin | [S/B] |
| Door panel | both | 2 buttons (S1/S2 inputs), red/green LEDs per button | button contacts; LED drive | Phoenix PT 8-pin | [S/B] |
| Speaker | out | 4 Ω speaker | 3.2 W class-D (bridge-tied PWM) | Phoenix PT 2-pin | [S/B] |
| External bell relay | out | relay contact (SWITCH1, changeover) | bell-transformer voltage, ~1-2 A [A] | Phoenix PT 3-pin | [S/B] |
| microSD | both | WAV files and configuration (SPI) | 3.3 V | Hirose DM3AT | [S/B] |
| UART | both | console, via MAX3232 [B] | RS-232 levels [I] | 1x4 1.27 mm | [B] |
| Wi-Fi | RF | MQTT, NTP | 2.4 GHz | ESP32-WROVER-B module antenna | [S/B] |
| Boot, reset | in | buttons | — | tactile | [B] |

## 3. Power
- AC or DC input through a bridge rectifier (diodes) to +VDC [S/I].
- NCP1117-5 linear to +5V (amplifier) and NCP1117-3.3 to +3V3 (ESP32, SD, RTC) [B]. Linear drop from rectified
  doorbell voltage dissipates watts at amplifier peaks: (V_DC − 5 V) × I [I].
- DS3231M RTC with backup coin cell [S/B].
- Amplifier peaks ~0.8-1 A at 5 V for 3.2 W into 4 Ω [I]; ESP32 Wi-Fi ~350 mA peaks [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Buttons | 2, with LED indicators | [S] |
| REQ-2 | Audio | 4 Ω speaker, class-D 3.2 W | [S] |
| REQ-3 | Storage | SD card for audio and configuration | [S] |
| REQ-4 | Connectivity | Wi-Fi with integrated antenna, MQTT, NTP | [S] |
| REQ-5 | Clock | battery-backed RTC | [S] |
| REQ-6 | Relay | triggers an external doorbell | [S] |
| REQ-7 | Supply | AC or DC from existing doorbell supplies | [S] |

## 5. What we care about (in priority order)
1. Power and heat: linear regulators from rectified AC dissipate significant power at amplifier peaks; bulk capacitance
   after the rectifier to ride through mains-frequency ripple [I].
2. Class-D amplifier (MAX98357A, I2S input) output: switching edges into speaker wires (EMI); supply decoupling at the
   amplifier; keep its loop away from the RTC crystal-less oscillator and the module antenna [I].
3. Door-panel inputs come over long wires: input protection/filtering and Schmitt buffering (74LVC2G14) [B/I].
4. Relay coil drive with flyback diode; relay contacts isolated from logic [I].
5. ESP32 module antenna at a board edge with copper keep-out [S/I].

## 6. Constraints
- Pluggable 3.5 mm terminal blocks for all field wiring [B].

## 7. Parts
- Used by the reference board (free to change): ESP32-WROVER-B, MAX98357A, DS3231M, NCP1117-5.0, NCP1117-3.3,
  MAX3232, 74LVC2G14, HJR 1-2C relay, Hirose microSD [B].

## 8. Open questions and assumptions
- Input voltage range and transformer VA [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 68.61 × 68.6 mm, 79 footprints, 84 nets; 26 resistors, 22 capacitors, 10 diodes, 2 LEDs, 1 transistor [B].
