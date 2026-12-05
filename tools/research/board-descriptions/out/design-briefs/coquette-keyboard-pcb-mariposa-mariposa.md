# mariposa: battery-powered wireless microcontroller board for the coquette keyboard

Corpus id: `coquette-keyboard-pcb-mariposa-mariposa` · Source: https://github.com/coquette-keyboard/pcb-mariposa @ `092daf4cc14a` (EUPL-1.2) · Evidence: thin

## 1. Goal
The controller board of the coquette keyboard; the keyboard's switch "shields" plug into it [S]. From the parts and
nets it is a wireless BLE keyboard controller built on a Raytac MDBT53 module (nRF5340-based [I]) [B] with USB-C, a single-cell battery charger, a low-power
display, addressable RGB output and flat-cable connectors to the key shields [I]. Success: long battery life, reliable
USB and BLE, all key channels scanned [I]. The authors state the design is untested [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | power and USB 2.0 data (D+/D-, MCU_D+/-) | 5 V; 12 Mbit/s | USB-C 16-pin | [B/I] |
| Battery | in | single-cell Li-ion/LiPo (+BATT, thermistor bat_ts) | 3.0-4.2 V | JST SH | [B/I] |
| Key shields | in | 24 key channels (ch1-ch24), control lines | 3.3 V logic | 28-pin and 10-pin 0.5 mm FPC (Hirose FH12) | [B/I] |
| Display | out | SPI (sck, mosi, cs, dcx), extcomin, disp, extmode | memory-LCD style, 3.3 V | FPC / JST SH | [B/I] |
| RGB out | out | addressable LED data (argb_data_out) | 5 V or VCC level via SN74LV1T125 buffer | JST SH 3-pin | [B] |
| I2C / expansion | bidirectional | sda/scl | 3.3 V | JST SH 4-pin | [B] |
| Debug | bidirectional | SWD | 3.3 V | Tag-Connect TC2030, 2×3 socket | [B] |
| Buttons | in | reset, user | — | 2 push buttons | [B] |

## 3. Power
- USB VBUS 5 V and battery, ORed by two LM66100 ideal diodes [B/I].
- BQ25170 linear Li-ion charger with thermistor input, power-good and status outputs [B].
- TPS62842 ultra-low-Iq buck (~60 nA Iq) for the logic rail VCC [B/I].
- TPS22917 load switch (vcc_en) to cut power to peripherals (LEDs, display) in sleep [B/I].
- Battery voltage sense (BATT_READ) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Role | microcontroller board for the coquette keyboard shields | [S] |
| REQ-2 | Battery operation | single cell with charger | [I] |
| REQ-3 | Key channels | 24 | [B/I] |

## 5. What we care about (in priority order)
1. BLE radio: the MDBT53 module's integrated antenna needs a copper keep-out under and around it and a board-edge
   position, per the module datasheet [B/I].
2. Low quiescent current: leakage paths and always-on parts matter more than speed [I].
3. Buck converter (TPS62842, MHz-class) switch loop compact, away from the 32.768 kHz crystal and antenna [I].
4. USB 2.0 pair (90 Ω) from USB-C to MCU [I].
5. Fine-pitch FPC connectors carrying all key channels [B].

## 6. Constraints
- Board shape and FPC positions fixed by the coquette keyboard mechanics (not stated) [A].
- Untested, no compliance claims [S].

## 7. Parts
- Required or named by the source: none [S].
- Used by the reference board (free to change): Raytac MDBT53 BLE module, BQ25170 charger, TPS62842 buck, TPS22917 load switch, 2 × LM66100,
  SN74LV1T125 buffer, 32.768 kHz crystal, GCT USB4105 USB-C, Hirose FH12 FPC connectors, JST SH connectors [B].

## 8. Open questions and assumptions
- Display type (nets suggest a Sharp memory LCD) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 36.0 × 77.48 mm, 88 footprints, 111 nets; 16 resistors, 27 capacitors, 3 inductors, 11 diodes, 1 LED [B].
