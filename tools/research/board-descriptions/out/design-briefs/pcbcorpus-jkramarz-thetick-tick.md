# The Tick: compact ESP32-C3 board that logs and injects Wiegand/OSDP access-control credentials

Corpus id: `pcbcorpus-jkramarz-thetick-tick` · Source: https://github.com/jkramarz/TheTick @ `74d8d6b81eab` (GPL-3.0-only) · Evidence: rich

## 1. Goal
A small security-auditing tool that installs in-line behind an access-control card reader to log and replay the
credentials passing on its data lines, for red-team facility assessments [S]. It taps Wiegand, magstripe clock-and-data
and basic OSDP (RS-485), with Wi-Fi and BLE for control, on an ESP32-C3 [S]. Success: the board powers from the reader's
supply (up to 25 V DC), reads/drives the data lines safely (up to 16 V), and fits behind a reader [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power/data to reader | in/out | VDC power, D0/D1 data lines with sense, AUX | VDC up to 25 V; data up to 16 V | Kyocera AVX 9176 IDC (20 AWG) | [S/B] |
| RS-485 (OSDP) | bidirectional | half-duplex bus (DE/RE, RX, TX) | RS-485 differential | same field connector | [S/B] |
| USB | in | power and programming for ESP32-C3 | USB 2.0 FS | on the SuperMini module | [B/I] |
| LCD/I2C header | bidirectional | optional display (SDA/SCL) | 3.3 V | 1x4 header | [B] |
| Battery/expansion | in | BAT EXP pads | — | pads | [B] |
| Buttons | in | RST, BOOT | — | tactile | [B/I] |

## 3. Power
- Field supply VDC (up to 25 V) into a TPS54202 buck to +5V/+3.3V class, with automatic source switching between the
  reader supply and USB [S/B]. THVD1410 RS-485 transceiver [B]. Data-line level translation and sensing (V_SENSE,
  D0/D1 SENSE) tolerate up to 16 V [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SoC | ESP32-C3 (Wi-Fi + BLE) | [S] |
| REQ-2 | Protocols | Wiegand, magstripe clock&data, basic OSDP | [S] |
| REQ-3 | Max supply voltage | 25 V DC | [S] |
| REQ-4 | Max data-line voltage | 16 V | [S] |
| REQ-5 | Configurable D0/D1 | yes | [S] |
| REQ-6 | Field connector | Kyocera AVX 9176 IDC for up to 20 AWG wire | [S] |
| REQ-7 | Auto power-source switching | between field supply and USB | [S] |

## 5. What we care about (in priority order)
1. Buck converter from up to 25 V: input and switch-node loop, inductor sized for the step-down; f_sw of the TPS54202
   (~500 kHz class, confirm) and input protection against the field supply [S/I].
2. Level translation and protection on D0/D1/AUX: these lines run at up to 16 V and connect to field wiring; clamps and
   series resistors isolate the 3.3 V ESP32 [S/I].
3. RS-485 transceiver: differential pair to the field, biasing and termination, DE/RE control [B/I].
4. RF: ESP32-C3 antenna at a board edge, copper keep-out [I].
5. Small outline that fits behind a reader [S].

## 6. Constraints
- Compact rectangular board (field connectors on one edge) with IDC footprints that also accept bare wire [S].

## 7. Parts
- Required or named by the source: ESP32-C3, RS-485 transceiver, Kyocera AVX 9176 connectors [S].
- Used by the reference board (free to change): ESP32-C3 SuperMini module, TPS54202 buck, THVD1410 RS-485 [B].

## 8. Open questions and assumptions
- Exact clamp/translation scheme for the 16 V data lines [A].
- Buck switching frequency and input transient rating [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 33.0 × 22.5 mm, 37 footprints, 32 nets; 13 resistors, 6 capacitors, 1 inductor, 4 transistors;
silk "BAT EXP / SDA SCL +3V GND / github.com/jkramarz/TheTick" [B].
