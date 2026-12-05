# Olimex ESP32-POE rev M2: ESP32 IoT board with 100 Mbit Ethernet and Power over Ethernet

Corpus id: `olimex-esp32-poe-esp32-poe-rev-m2` · Source: https://github.com/OLIMEX/ESP32-POE @ `deb38a377d50` (Apache-2.0) · Evidence: partial

## 1. Goal
A development board for Internet-of-Things nodes that connects by Wi-Fi/BLE or wired 100 Mbit Ethernet and can be
powered over the Ethernet cable, so sensors and actuators need no separate supply [S]. It also has USB programming and
a Li-ion battery option with low deep-sleep current (< 100 µA) [S/B/I]. Success: PoE-powered operation from an
802.3af source with isolated power conversion, stable Ethernet link, and low sleep current on battery [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Ethernet with PoE | bidirectional / in | 10/100BASE-TX (TD±, RD±) and PoE power | 100 Ω diff; PoE 37-57 V, class ≤ ~13 W | RJ45 with integrated magnetics (LPJ4112CNL class) | [S/B] |
| USB | in | 5 V power, serial programming (CH340) | USB 2.0 FS, 90 Ω diff | micro-USB | [B] |
| Battery | in/out | Li-ion cell, charged at 4.2 V | single cell [I] | battery connector [I] | [B/I] |
| GPIO headers | bidirectional | ESP32 GPIO, I2C (GPIO13/16), UART, SD (HS2) | 3.3 V | 2× 1x10 headers (optional) and a 10-pin UEXT | [B] |
| Button | in | user (GPI34) | — | — | [B] |
| Wi-Fi/BLE | RF | 2.4 GHz | — | ESP32-WROOM-32E module antenna | [B] |

## 3. Power
- PoE: TPS2378 PD controller, then an isolated/flyback DC-DC (TX4138 controller with transformer) to +5VP [B/I];
  isolation 1500 V class between cable and board as for 802.3af [I].
- USB 5 V (+5V_USB), merged into +5V [B].
- 3.3 V: TPS62A02 buck to +3.3V; separate +3.3VLAN for the PHY [B].
- Li-ion charger TP4054 (4.2 V) [B].
- Deep-sleep current < 100 µA requires PHY power switching (GPIO12 PHY_PWR) [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | ESP32 (WROOM-32E module) with Wi-Fi/BLE | [B] |
| REQ-2 | Ethernet | 100 Mbit, LAN8710A PHY via RMII | [S/B] |
| REQ-3 | PoE | IEEE 802.3 compliant incl. legacy pre-standard (Si3402-B named in text; TPS2378 on board) | [S/B] |
| REQ-4 | Deep-sleep current | < 100 µA | [S] |
| REQ-5 | Programmer | on-board USB-serial | [S] |

## 5. What we care about (in priority order)
1. PoE isolation and high voltage: 37-57 V from the cable, isolated converter; creepage/clearance across the isolation
   barrier (1500 V class) between primary and secondary sides [I].
2. Isolated DC-DC converter hot loops: switching node and transformer primary/secondary loops; f_sw ~250 kHz class (confirm
   from TX4138 datasheet); EMI near Ethernet pairs [I].
3. Ethernet pairs TD±/RD± 100 Ω differential to the magnetics; RMII 50 MHz clock (EMAC_CLK_OUT) to the PHY with short,
   clean routing [B/I].
4. RF: ESP32 module antenna at the board edge with copper keep-out [I].
5. USB D+/D- 90 Ω to CH340 [B/I].
6. Low leakage for sleep current [S/I].

## 6. Constraints
- Narrow board with the RJ45 and USB on the edges, ESP32 antenna at the opposite end [I].

## 7. Parts
- Required or named by the source: ESP32, Si3402-B PoE (as stated) [S].
- Used by the reference board (free to change): ESP32-WROOM-32E-N4, LAN8710A, TPS2378 PD, TX4138 converter,
  TPS62A02 buck, TP4054 charger, CH340X USB-serial, RJP-003TC1 (LPJ4112CNL) RJ45 magjack, 2× IT1185AU2 magnetic
  parts (role to confirm [A]), 3× WPM2015 P-MOSFETs, micro-USB, UEXT header [B].

## 8. Open questions and assumptions
- The text names Si3402-B but the board has TPS2378 + TX4138; revision M2 changed the PoE chipset [A].
- PoE class and output power available to user loads [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 28.0 × 80.0 mm, 143 footprints, 119 nets; 52 resistors, 27 capacitors, 5 inductors, 9 diodes;
silk "4 Layer PCB ... Dimensions: 28x80mm" [B].
