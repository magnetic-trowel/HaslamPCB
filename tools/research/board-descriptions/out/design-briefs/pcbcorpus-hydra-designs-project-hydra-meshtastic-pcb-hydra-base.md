# Project Hydra Base: carrier board for the Hydra Meshtastic LoRa core module

Corpus id: `pcbcorpus-hydra-designs-project-hydra-meshtastic-pcb-hydra-base` · Source: https://github.com/Hydra-Designs/project-hydra-meshtastic-pcb @ `3ff34b532b74` (GPL-3.0-only) · Evidence: partial

## 1. Goal
The Hydra project is a minimalist Meshtastic node built from an ESP32-WROOM-32U and an Ebyte E22-900M30S 1 W LoRa
module [S]. This "Base" board is a simple carrier that holds the Hydra core module and brings its power and
peripherals (OLED, GPS, button, battery sense) out to connectors [B/I]. Success: the core plugs in, receives 5 V and
connects to its peripherals [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Power | in | single 5 V input (no reverse or over-voltage protection on the core) | 5 V, ~1 A peak during 1 W TX [I] | 2-pole 5 mm screw terminal | [S/B] |
| Battery | in | battery or sense input | Li-ion [A] | JST PH 2-pin | [B] |
| OLED | bidirectional | I2C display | 3.3 V | 1x4 header | [S/B] |
| GPS | bidirectional | UART GPS | 3.3 V, switchable power | 1x4 header | [S/B] |
| Button | in | user button | — | 1x2 header | [S/B] |
| Core module | — | Hydra core (ESP32 + E22 LoRa) | — | module footprint | [B] |

## 3. Power
- 5 V into the core, which has its own 3.3 V buck and a switchable 3.3 V rail for GPS [S]. Resistor divider for
  battery sense (2 resistors) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host module | Hydra core (ESP32-WROOM-32U + E22-900M30S) | [S/B] |
| REQ-2 | Input | 5 V only | [S] |

## 5. What we care about (in priority order)
1. 5 V supply path sized for 1 W LoRa TX bursts (~1 A class) [S/I].
2. Antenna connectors on the core (ESP32 U.FL and LoRa) need clearance to the board edge or enclosure [I].

## 6. Constraints
- Must never be powered without the antenna on the LoRa module [S].

## 7. Parts
- Used by the reference board (free to change): Hydra core module, Altech AK300 terminal, JST PH, 2.54 mm headers [B].

## 8. Open questions and assumptions
- Exact role of the base board inferred [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 72.39 × 83.82 mm, 13 footprints, 19 nets [B].
