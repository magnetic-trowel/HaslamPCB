# ESP32 4-channel relay board: Wi-Fi controlled relays with USB-C power and programming

Corpus id: `pcbcorpus-leomanangka-esp32-4-channel-relays-esp32-4-channel-relays` · Source: https://github.com/leomanangka/esp32-4-channel-relays @ `3c7d3b1eb80e` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A compact home/hobby automation board that switches lights, fans, motors and similar loads with four relays under
control of an ESP32-WROOM-32 over Wi-Fi [S]. USB-C supplies power and programming [S]. Each relay's COM/NO/NC
contacts go to screw terminals [S/B]. Success: independent reliable switching of four loads, easy firmware upload,
safe separation of the switched circuits from the logic [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | in + bidirectional | 5 V power; USB serial (CH340C) for programming with auto-reset (DTR/RTS) | USB 2.0 FS 90 Ω; 5 V up to ~0.5 A | USB-C | [S/B] |
| Relay contacts ×4 | out | COM, NO, NC per relay | SRD-05VDC: 10 A at 250 VAC / 30 VDC rating [I] | 3-pole 5.08 mm screw terminals | [S/B] |
| Wi-Fi / BT | RF | ESP32 module antenna | 2.4 GHz | WROOM-32 PCB antenna | [S/B] |
| Buttons | in | RESET and IO0 (boot) | — | 2 tactile | [B] |
| LEDs | out | power and relay status | — | 5 LEDs | [B] |

## 3. Power
- 5 V from USB-C (+5V/VCC) drives the relay coils (~70-90 mA each, ~0.35 A all on [I]) and AMS1117-3.3 LDO to +3.3V
  for the ESP32 (Wi-Fi peaks ~350 mA) [B/I]. LDO dissipation (5 − 3.3 V) × I up to ~0.6 W [I].
- PRTR5V0U2X ESD protection on USB data [B].
- Relay coils driven by transistors through PC817 optocouplers, with flyback diodes [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Relays | four independently controlled 5 V relays, one GPIO each | [S] |
| REQ-2 | MCU | ESP32-WROOM-32 | [S] |
| REQ-3 | Load connection | terminal blocks | [S] |
| REQ-4 | Power and programming | USB Type-C | [S] |
| REQ-5 | Small form factor | — | [S] |

## 5. What we care about (in priority order)
1. Isolation of switched circuits: relay contacts may carry mains; creepage/clearance between contact nets (COM/NO/NC)
   and the low-voltage side, and between channels, per the load voltage (≥ ~3-6 mm for 230 VAC reinforced/basic,
   confirm against IEC 62368) [I].
2. Contact current: up to 10 A through relay pins and terminals; wide copper on the contact nets [I].
3. Antenna keep-out for the WROOM-32 module at a board edge, away from relays and terminals [I].
4. Relay coil switching transients: flyback diodes at each coil; keep coil loops away from the ESP32 [I].
5. USB FS pair (90 Ω) to CH340C [B].

## 6. Constraints
- 2-layer board, hobby fabrication [B].

## 7. Parts
- Required or named by the source: ESP32-WROOM-32, four 5 V relays, terminal blocks, USB-C [S].
- Used by the reference board (free to change): SRD-05VDC-SL-C ×4, PC817 ×4, CH340C, AMS1117-3.3, PRTR5V0U2X,
  HRO TYPE-C-31-M-12, Phoenix MKDS 5.08 mm terminals ×4 [B].

## 8. Open questions and assumptions
- Intended load voltage (mains or low voltage) sets the spacing requirement [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 86.44 × 86.64 mm, 63 footprints, 90 nets; 16 resistors, 9 capacitors, 4 diodes, 5 LEDs,
5 transistors; title block "ESP32 4 Channel Relays" [B].
