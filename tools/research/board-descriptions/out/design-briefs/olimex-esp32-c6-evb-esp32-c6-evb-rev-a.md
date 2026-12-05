# Olimex ESP32-C6-EVB: Wi-Fi 6 / BLE / Zigbee home-automation board with 4 relays and 4 inputs

Corpus id: `olimex-esp32-c6-evb-esp32-c6-evb-rev-a` · Source: https://github.com/OLIMEX/ESP32-C6-EVB @ `7b66d23cabba` (CERN-OHL-1.2) · Evidence: partial

## 1. Goal
An evaluation and smart-home control board built around the ESP32-C6 (Wi-Fi 6, Bluetooth 5 LE, Zigbee/Thread for
Matter) [S]. It switches four relay outputs and reads four isolated digital inputs, powered from a wide DC input or
USB, and fits a 3D-printed case [S/B/I]. Users are makers and installers building Matter/Smart-Home controllers [S].
Success: reliable wireless control of the relays from 8-50 V DC power with good radio range [B/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | main supply | 8-50 V DC | screw terminal | [B] |
| USB-C | bidirectional | power (5 V) and USB serial/JTAG (ESP32-C6 native USB) | USB 2.0 FS, 90 Ω | USB-C receptacle (CC1/CC2) | [B] |
| Relays REL1-REL4 | out | dry contacts (NO/COM/NC), high-voltage warning symbol at each | Sunhold RAS-05-15 class, ~10-15 A 250 V AC contacts [I] | 3-pole 5.0 mm screw terminals | [B] |
| Inputs In1-In4 | in | digital inputs through PC817 optocouplers | wide voltage [A] | 2-pole 5.0 mm screw terminals | [B] |
| UEXT-style / GPIO | bidirectional | UART, LP UART, LP I2C, SPI/SDIO | 3.3 V | header | [B] |
| Button, LED | in/out | BUT1, USER_LED1, reset/boot | — | on board | [B] |
| Antenna | RF | 2.4 GHz | PCB antenna of the module | WROOM module | [B] |

## 3. Power
- 8-50 V DC → TX4138 step-down to +5V_EXT (≈1-2 A class, confirm input max and f_sw from datasheet) [B/I].
- +5V from either +5V_EXT or +5V_USB through diode-OR [B/I].
- +5V → SY8089 synchronous buck (≈1.5 MHz, up to 2 A) to +3.3 V for the module (Wi-Fi peaks ~350-500 mA) [B/I].
- Relay coils at 5 V (RAS-0515, ~70-80 mA each [I]), driven by 4 transistors with flyback diodes [B/I].
- ILIM net: current limit on the USB / 5 V path [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | ESP32-C6 (WROOM-1, 4 MB) | [S/B] |
| REQ-2 | Wireless | Wi-Fi 6, BLE 5, Zigbee / Matter | [S] |
| REQ-3 | Power input | 8-50 V DC, or USB | [B] |
| REQ-4 | Outputs | 4 relays | [B] |
| REQ-5 | Inputs | 4 digital inputs | [B] |
| REQ-6 | Enclosure | fits a 3D-printed case | [S] |

## 5. What we care about (in priority order)
1. Relay contact isolation: the board marks each relay output with a high-voltage symbol, so treat the contacts as
   mains (250 V AC); creepage/clearance between contact copper and the coil/logic side must meet reinforced
   insulation (several mm, slots under the relay if needed), and contact traces carry up to ~10 A [B/I].
2. RF: module antenna at the board edge with copper keep-out under and around it [I].
3. Input buck from up to 50 V: hot loop and switch node noise; input surge [I].
4. Isolated inputs: PC817 optocoupler barrier between field wiring and logic; keep field-side copper apart from
   logic copper across each optocoupler [B/I].
5. Relay coil drive: flyback diodes at each coil; coil current return separate from the radio supply [I].
6. USB 2.0 FS pair (90 Ω) from USB-C to the module [B].

## 6. Constraints
- 2-layer, low-cost Olimex production board [B/I].
- Screw terminals on board edges for field wiring; case outline from the 3D-printed enclosure [S/I].

## 7. Parts
- Required or named by the source: ESP32-C6 [S].
- Used by the reference board (free to change): ESP32-C6-WROOM-1-N4, TX4138 buck, SY8089 buck, 4× Sunhold RAS-0515
  relays with transistor drivers, 4× PC817 optocouplers, DG306 5.0 mm terminals (3-pole ×4, 2-pole ×4-5), 2-mm DC
  jack, USB-C [B].

## 8. Open questions and assumptions
- Exact relay contact rating and the certified mains use (the board marks the outputs as high voltage) [A].
- Input voltage range of In1-In4 [A].
- TX4138 maximum input voltage versus the 8-50 V silk marking [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 100.0 × 70.0 mm, 121 footprints, 87 nets; 34 resistors, 11 capacitors, 2 inductors, 19 diodes,
4 transistors; silk "8-50VDC", "ESP32-C6-EVB Rev.A" [B].
