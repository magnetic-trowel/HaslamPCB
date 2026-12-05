# Data manager: ESP32 logger for a CAN bus and an isolated serial link, with microSD and USB

Corpus id: `d3c-data-manager-data-manager` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
The source text describes only the PCBench dataset [S]. From parts and nets this is a data-acquisition node: an ESP32
listens to a CAN bus (passed through two RJ45 jacks) and to an external device's UART through a digital isolator,
stores data on a microSD card and makes it available over Wi-Fi; USB provides flashing and a console [B/I]. Success:
no dropped CAN frames, galvanic isolation of the external serial device, reliable SD logging [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CAN bus | bidirectional | CANH/CANL, daisy-chained | up to 1 Mb/s, 120 Ω [I] | 2x RJ45 (8P8C) | [B] |
| External serial | bidirectional | isolated UART (TX_EXT/RX_EXT) with external supply VCC_EXT/GND_EXT | logic level on the far side | RJ12/RJ25 6P6C | [B] |
| USB | bidirectional / power in | FT231X USB-UART with auto-reset (DTR/RTS), 5 V | USB 2.0 full speed | micro-USB B | [B] |
| microSD | bidirectional | storage | SD 1-bit (CLK, CMD, DAT0) | microSD socket | [B] |
| Wi-Fi/BT | RF | wireless access | 2.4 GHz | ESP32 module antenna | [B] |

## 3. Power
- 5 V from USB; AP2210 3.3 V LDO for the ESP32, CAN transceiver and SD [B]. ESP32 TX peaks ~400 mA [I].
- External side of the isolator powered from the external device (VCC_EXT) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | CAN interface | TCAN334 3.3 V transceiver | [B] |
| REQ-2 | Isolated serial | SI8621 2-channel digital isolator | [B] |
| REQ-3 | Storage | microSD | [B] |

## 5. What we care about (in priority order)
1. Isolation barrier: no copper of the GND/3V3 domain crosses under the SI8621 to the GND_EXT domain; creepage per the
   isolator's rating [B/I].
2. Antenna keep-out for the ESP32 module at a board edge [I].
3. CAN pair from transceiver to the two RJ45s, 120 Ω differential, with optional termination [I].
4. USB full-speed pair (90 Ω nominal) [I].

## 6. Constraints
- Board note: 2-layer, 35 µm copper, top-only silkscreen, green mask [B].

## 7. Parts
- Used by the reference board: ESP32-WROOM-32D, FT231XS, TCAN334, SI8621AB, AP2210-3.3, Hirose microSD socket, RJ45 and
  RJ12 jacks [B].

## 8. Open questions and assumptions
- What device sits on the isolated serial link and on the CAN bus [A].
- Whether the board can be powered from the CAN connector [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 74.0 × 38.0 mm, 38 footprints, 75 nets; 8 resistors, 11 capacitors, 1 diode, 2 transistors [B].
