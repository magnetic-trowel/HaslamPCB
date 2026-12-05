# Siedle In-Home bus client: bus-powered ESP32 interface for a Siedle door intercom

Corpus id: `pcbcorpus-angelnu-esphome-siedle-bus` · Source: https://github.com/angelnu/esphome @ `ad19ea140316` (Apache-2.0) · Evidence: rich

## 1. Goal
A small board that connects a Siedle In-Home two-wire intercom bus to home automation (Home Assistant via ESPHome):
it listens to bus messages (e.g. door bell) and can send commands (e.g. door opener), powered only from the bus [S].
Success: decode and send 32-bit bus messages without disturbing bus communication, staying within the bus's 15 mA
power budget [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Siedle bus Ta+/Tb- | bidirectional | power and data on 2 wires | 27 V, ≤ 15 mA draw; bits of 2 ms, signalled by loading the bus with 200 Ω (1) or 10 Ω ∥ 200 Ω (0) | 2-pin 5.08 mm screw terminal | [S/B] |
| Serial programming | bidirectional | 3.3 V, TX, RX, GND | 3.3 V UART | 4-pin 2.54 mm header | [S] |
| Wi-Fi | RF | Home Assistant link | 2.4 GHz | ESP32 module antenna | [S] |
| Buttons | in | reset, boot | — | 2 tactile | [B] |

## 3. Power
- Bus 27 V through a gyrator (MOSFET "virtual inductor") so the supply looks high-impedance to AC data and draws
  ≤ 15 mA DC [S].
- MP1584EN buck module steps down to 3.3 V-5 V; a 1 F 5 V supercapacitor and 2× 220 µF electrolytics buffer the
  ESP32's Wi-Fi peaks (~300-500 mA) that the bus cannot supply [S/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Power | from the bus only, ≤ 15 mA at 27 V | [S] |
| REQ-2 | AC impedance | high, via gyrator, so bus data is unaffected | [S] |
| REQ-3 | TX | 200 Ω load to prepare, 10 Ω in parallel for a 0 bit; 2 ms bits | [S] |
| REQ-4 | RX | PNP carrier/bit detector | [S] |
| REQ-5 | MCU | ESP32-WROOM-32, 8 MB flash, ESPHome | [S] |
| REQ-6 | Enclosure | 3D-printed box; PCB fixed by 3× M2 screws | [S] |

## 5. What we care about (in priority order)
1. Bus interface integrity: gyrator, carrier detector and load-switch MOSFETs must not load the bus at audio/data
   frequencies; the 10 Ω load path carries ~2.7 A pulses briefly at 27 V, so its copper and MOSFET must take them [S/I].
2. Energy buffering: supercap and electrolytics charge slowly from the 15 mA budget and supply Wi-Fi bursts; low-ESR
   path to the ESP32 [S/I].
3. Buck module switch noise near the bus detector and the ESP32 antenna [I].
4. Wi-Fi antenna at the board edge with keep-out, inside a plastic box [I].
5. 27 V bus spacing from 3.3 V logic (low voltage, normal clearances) [I].

## 6. Constraints
- Fits the 3D-printed box: 3× M2 mounting holes, wall mounting outside the board [S].
- Screw terminal for the bus [S].

## 7. Parts
- Required or named by the source: ESP32-WROOM-32 (8 MB), MP1584EN buck module, 1 F supercap, 2× 220 µF, 3× IRLML2402,
  2× BC807, screw terminal, 4-pin programming header, listed resistor values [S].

## 8. Open questions and assumptions
- Third bus wire (ETR) not used [S]. Supercap charge time at start-up [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 43.5 × 37.0 mm, 37 footprints, 48 nets; silk "Siedle Interphone Bus rev6 2025.8.2" [B].
