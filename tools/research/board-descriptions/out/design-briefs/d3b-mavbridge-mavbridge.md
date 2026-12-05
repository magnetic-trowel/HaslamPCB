# MAVLink WiFi bridge rev 2: ESP8266 Wi-Fi telemetry link for PX4 flight controllers

Corpus id: `d3b-mavbridge-mavbridge` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (MIT) · Evidence: thin

## 1. Goal
A small Wi-Fi bridge that plugs into a drone flight controller's telemetry port and relays MAVLink serial traffic to a
ground station over Wi-Fi [B/I]. Purpose read from the silk text ("MAVLink WiFi bridge") and parts; no upstream
description [B]. Success: reliable serial-to-Wi-Fi link powered from the flight controller's 5 V, light and small [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PX4 telemetry | bidirectional | 5 V power, UART TX/RX | 5 V; 57.6-921.6 kbit/s UART at 3.3 V | DF13 6-pin | [B/I] |
| UART header | bidirectional | programming / debug serial | 3.3 V | 1×4 pin header | [B] |
| Expansion | bidirectional | GPIO12-16 etc. | 3.3 V | 2×5 1.27 mm header | [B] |
| Wi-Fi | RF | 2.4 GHz 802.11 b/g/n | module PCB antenna | ESP-12E | [B] |
| Button / LEDs | in/out | boot (GPIO0) button, 2 LEDs | — | — | [B] |

## 3. Power
- 5 V from the flight controller; AP7361 1 A LDO to 3.3 V [B]. The ESP8266 draws ~70 mA average with ~300-400 mA TX
  peaks, so bulk capacitance on 3.3 V matters [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host connector | PX4 DF13 6-pin telemetry | [B] |
| REQ-2 | Radio | ESP8266 (ESP-12E) | [B] |

## 5. What we care about (in priority order)
1. Module antenna at a board edge with copper keep-out [I].
2. 3.3 V supply transients during Wi-Fi TX bursts [I].
3. Boot-strap resistors on GPIO0/GPIO2/GPIO15/CH_PD for correct boot [I].

## 6. Constraints
- Small and light for airborne use [I].

## 7. Parts
- Used by the reference board (free to change): ESP-12E module, AP7361 LDO, Hirose DF13 connector, tact switch [B].

## 8. Open questions and assumptions
- UART baud rate and whether 5 V-tolerant level shifting is needed for the FC side [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 34.0 × 23.75 mm, 38 footprints, 20 nets; 11 resistors, 3 capacitors, 3 diodes, 2 LEDs [B].
