# Libre Solar UEXT ESP32-C3: Wi-Fi/Bluetooth add-on for a UEXT connector

Corpus id: `libresolar-uext-esp32-c3-uext-esp32-c3` · Source: https://github.com/LibreSolar/uext-esp32-c3 @ `01b37743432a` (CERN-OHL-W-2.0) · Evidence: partial

## 1. Goal
A small plug-in board that gives a host device (e.g. a Libre Solar charge controller or BMS) Wi-Fi and Bluetooth LE by
plugging into its UEXT connector and talking to the host MCU over UART [S]. It can be flashed over its own USB port,
which also powers it during firmware upgrades [S]. Success: reliable UART link to the host, good radio range, and
standalone USB flashing [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| UEXT | bidirectional / power in | UART (UEXT_TX/RX) to host, 3.3 V supply | 3.3 V logic | 2x5 2.54 mm socket | [S/B] |
| USB | bidirectional / power in | ESP32-C3 native USB (flash, console), 5 V | USB 2.0 full speed | micro-USB B | [S/B] |
| Radio | RF | Wi-Fi 2.4 GHz, BLE | 2.4 GHz | module PCB antenna | [S/B] |
| LED, reset | out/in | status LED, ~RESET | — | — | [B] |

## 3. Power
- Normally 3.3 V from the UEXT host [S/I].
- From USB: AP2210 3.3 V LDO from 5 V VBUS, so the board runs without the host for flashing [S/B]; a diode separates
  the sources [B/I]. ESP32-C3 peaks ~350 mA during transmit [I].
- NUP4202 ESD protection on the USB lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host interface | UEXT connector, UART | [S] |
| REQ-2 | Flashing | built-in USB port | [S] |
| REQ-3 | Supply for upgrades | internal supply from USB | [S] |
| REQ-4 | Radio | Wi-Fi + BLE (ESP32-C3) | [S/B] |

## 5. What we care about (in priority order)
1. Antenna keep-out: the module's PCB antenna needs no copper beneath or beside it and should overhang or sit at a
   board edge [I].
2. Supply transients: ~350 mA TX bursts on 3.3 V; bulk capacitance near the module [I].
3. USB full-speed pair (90 Ω nominal), ESD at the connector [B/I].

## 6. Constraints
- Plugs directly onto a UEXT header (2x5, 2.54 mm) [S]; small board [I].
- Prototype made via AISLER [B].

## 7. Parts
- Required or named by the source: ESP32-C3 [S].
- Used by the reference board (free to change): ESP32-C3-MINI-1 module, AP2210-3.3 LDO, NUP4202 ESD, micro-USB
  receptacle [B].

## 8. Open questions and assumptions
- Whether the UEXT 3.3 V pin can supply the radio's peak current on all hosts [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 14.0 × 32.0 mm, 17 footprints, 40 nets; 2 resistors, 5 capacitors, 1 diode [B].
