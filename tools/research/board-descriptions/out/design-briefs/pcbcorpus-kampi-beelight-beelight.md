# BeeLight: coin-cell Zigbee light and environmental sensor with nRF54L module

Corpus id: `pcbcorpus-kampi-beelight-beelight` · Source: https://github.com/Kampi/BeeLight @ `ff38ae169167` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A small battery-powered home-automation sensor that reports temperature, humidity, pressure, air quality (IAQ, CO2 and
VOC equivalents), light intensity and battery voltage over Zigbee to Zigbee2MQTT / Home Assistant [S]. It runs Zephyr
on an nRF54L module from a single coin cell and is simple enough to hand-assemble [S]. Success: long coin-cell life,
accurate environment readings, reliable Zigbee link, and a fit into a 40 × 42 × 20 mm printed housing [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Coin cell | in | battery | ~3 V (CR2032 class, confirm) | coin-cell holder | [S/A] |
| Zigbee | RF | 2.4 GHz 802.15.4 | module antenna | BL54L15 module | [S/B] |
| Debug | bidirectional | SWD for flashing (optional, removable) | 3 V | 2×5 1.27 mm | [S/B] |
| Join button | in | Zigbee pairing | — | tactile switch | [B] |
| LED | out | status | — | 1 LED | [B] |

## 3. Power
- Single coin cell, no regulator; all parts run directly from the cell [S/I].
- Battery-voltage measurement path switched by a transistor (Enable-Battery) so the divider does not drain the cell [B/I].
- BME688 gas-sensor heater pulses draw ~10-15 mA; coin-cell peak current and a reservoir capacitor matter [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | nRF54L module running Zephyr | [S] |
| REQ-2 | Measurements | temperature, humidity, pressure, IAQ, CO2 eq., VOC eq., light, battery voltage | [S] |
| REQ-3 | Power | single coin cell | [S] |
| REQ-4 | Housing | 40 × 42 × 20 mm, 3D printed | [S] |
| REQ-5 | Assembly | hand-solderable | [S] |
| REQ-6 | Protocol | Zigbee, Zigbee2MQTT compatible | [S] |

## 5. What we care about (in priority order)
1. Module antenna: keep-out and board-edge placement inside a small plastic housing [I].
2. Sensor accuracy: the BME688 must be thermally isolated from the MCU and other warm parts, and exposed
   to air; the light sensor needs an optical path to the housing window [I].
3. Coin-cell energy: µA sleep current, switched battery divider, peak-current buffering [I].

## 6. Constraints
- Fits the 40 × 42 × 20 mm housing [S].
- Programming connector optional, may be unsoldered after flashing [S].
- KiCad 9 with KiBot output generation [S].

## 7. Parts
- Required or named by the source: nRF54L-based module [S].
- Used by the reference board (free to change): Ezurio BL54L15 module, Bosch BME688, Broadcom APDS-9306 light sensor,
  Würth tactile switch [B].

## 8. Open questions and assumptions
- The upstream spec table says 32.0 × 24.0 mm; the board measures 32 × 29 mm, so the table value looks like a template
  default [A].
- Coin-cell type [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 32.0 × 29.0 mm, 25 footprints, 44 nets; 9 resistors, 6 capacitors, 1 LED, 1 transistor [B].
