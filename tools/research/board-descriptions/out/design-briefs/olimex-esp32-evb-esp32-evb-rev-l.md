# Olimex ESP32-EVB rev L: ESP32 IoT board with Ethernet, two relays, CAN, IR and Li-Po charger

Corpus id: `olimex-esp32-evb-esp32-evb-rev-l` · Source: https://github.com/OLIMEX/ESP32-EVB @ `a3ec2f448109` (Apache-2.0) · Evidence: partial

## 1. Goal
A general-purpose ESP32 Wi-Fi/BLE development and automation board for makers and small industrial users [S]. It adds
wired 100 Mbit Ethernet, two power relays for switching loads, a CAN interface, infrared transmit and receive, a
microSD card, a Li-Po charger and GPIO headers [S]. Variants use the ESP32-WROOM-32E (PCB antenna) or -32UE (external
antenna) and include an industrial -40..+85 °C version [S]. Success: reliable Ethernet even while the relays switch,
reliable start-up, and USB programming through the on-board serial bridge [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | power and serial programming/console via CH340X | 5 V; 12 Mbit/s USB full speed | micro USB | [S/B] |
| External 5 V | in | board supply | 5 V | 2 mm DC jack (+5V_EXT net) | [B] |
| Li-Po battery | in | backup supply, charged on board | 3.7-4.2 V | battery connector | [S/B] |
| Ethernet | bidirectional | 100BASE-TX via RMII PHY | 100 Ω differential pairs, 50 MHz RMII | RJ45 with magnetics | [S/B] |
| Relays (2) | out | dry-contact outputs (COM/NO/NC) | Sunhold RAS-0515: 5 V coil, ~10-15 A 250 V AC class contacts [B/I] | 2 × 3-pin 5.0 mm screw terminals | [S/B] |
| CAN | bidirectional | CAN_H/CAN_L | CAN up to 1 Mbit/s | connector with silk labels | [S/B] |
| IR | in/out | IR receiver (VS1838B, 38 kHz) and IR LED transmit | — | on board | [S/B] |
| microSD | bidirectional | SD card | 3.3 V | microSD socket (TFC-WXCP11-08) | [S/B] |
| UEXT / GPIO | bidirectional | I2C, SPI, UART, GPIO | 3.3 V | UEXT 2x5 and optional 2x20 header | [S/B] |
| Buttons | in | user button, reset | — | — | [B] |
| Antenna | RF | Wi-Fi/BLE 2.4 GHz | module PCB antenna or u.FL | ESP32 module | [S] |

## 3. Power
- Inputs: USB 5 V, external 5 V, or Li-Po battery, combined through diode ORing (BAT54C) [B/I].
- Li-Po charger TP4054 (linear, up to ~500 mA, 4.2 V) [B].
- 3.3 V from a TPS62A02 synchronous buck (~2 A, ~2.2 MHz class, confirm) [B/I]; separately switched/filtered +3.3VLAN
  for the PHY, powered after the 50 MHz oscillator starts [S/B].
- Supervisor (NCP303 voltage detector) for ESP32 enable/reset; optional battery voltage sense [S/B].
- CH340X powered from USB only [S].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ESP32-WROOM-32E or -32UE module | [S] |
| REQ-2 | Ethernet | LAN8710A RMII PHY, 50 MHz oscillator | [S/B] |
| REQ-3 | Relays | 2 | [S] |
| REQ-4 | CAN transceiver | 3.3 V CAN transceiver (MCP2562 class; SIT1050T on this revision) | [S/B] |
| REQ-5 | Temperature range | 0-70 °C commercial; -40..+85 °C industrial variant | [S] |
| REQ-6 | Li-Po charger | on board | [S] |
| REQ-7 | IR | receiver and transmitter | [S] |

## 5. What we care about (in priority order)
1. Relay switching vs Ethernet: relay coil and contact transients have upset the Ethernet PHY in earlier revisions;
   relay coils need flyback diodes, relay contact copper (rated for 250 V AC mains) needs reinforced-insulation
   creepage/clearance to logic and the Ethernet side, contact traces carry up to ~10 A, and PHY supply filtering
   matters [S/B/I].
2. Ethernet: RMII at 50 MHz between ESP32 and LAN8710A (short, matched-ish), PHY TX/RX pairs at 100 Ω to the magnetics,
   PHY powered after its clock starts [S/I].
3. Wi-Fi antenna: module PCB antenna at a board edge with copper keep-out under and around it [I].
4. Buck converter switching near the RF module and PHY; 2-layer board so ground continuity under signals matters [B/I].
5. IR receiver needs a quiet ground around its pads (noted as improved in rev C) [S].
6. CAN pair (120 Ω) to its connector [I].

## 6. Constraints
- Two mounting holes connected to GND [S].
- Two-layer board [B]; low-cost volume product [I].
- Board variants with internal or external antenna share one PCB [S].

## 7. Parts
- Required or named by the source: ESP32-WROOM-32E/-32UE, LAN8710A, 50 MHz oscillator, CH340 USB-serial, Li-Po
  charger, CAN transceiver, two relays, IR receiver [S].
- Used by the reference board (free to change): TPS62A02 buck, TP4054 charger, SIT1050T CAN transceiver, CH340X,
  VS1838B IR receiver, NCP303 supervisor, BAT54C diodes, 2× Sunhold RAS-0515 relays, 3× WPM2015 P-MOSFETs, DG306 5 mm
  screw terminals, UEXT connector, TFC-WXCP11 microSD socket, 2 mm DC jack [B].

## 8. Open questions and assumptions
- Contact rating to design for: the RAS-0515 family spans 10-15 A at 250 V AC; which load the board is meant to
  switch is not stated [A].
- External supply current limit [A].
- Revision L changes are not in the provided changelog excerpt [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 75.18 × 74.68 mm, 170 footprints, 132 nets; 59 resistors, 30 capacitors, 5 inductors, 13 diodes,
5 transistors [B].
