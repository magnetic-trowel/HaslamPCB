# ESP32 ATX Power Controller: Wi-Fi remote power/reset control for a PC motherboard

Corpus id: `pcbcorpus-valletw-esp-atx-power-esp-atx-power` · Source: https://github.com/valletw/esp-atx-power @ `aa33f61b839b` (MIT) · Evidence: rich

## 1. Goal
A small board that sits between a PC case's front-panel wiring and the ATX motherboard header so the computer can be
switched on, reset and monitored remotely from Home Assistant via ESPHome over Wi-Fi [S]. It presses the power and
reset buttons through optically isolated solid-state relays and reads the power and HDD LED signals [S]. Success:
remote power/reset works without disturbing the existing front-panel buttons, LED states are read correctly, and the
board is cheap to have assembled by JLCPCB [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| ATX front-panel headers | bidirectional | PWR SW, RST SW (outputs via SSR), PWR LED, HDD LED (inputs via isolation) | motherboard front-panel levels (~3.3-5 V, mA) | double 2.54 mm pin header (2x9), pass-through to case | [S/B] |
| USB-C | bidirectional / power in | ESP32-C3 native USB-CDC and JTAG, 5 V | USB 2.0 full speed | USB-C receptacle | [S/B] |
| External 5 V | power in | alternative supply | 5 V | on the pin header | [S] |
| Wi-Fi | RF | Home Assistant link | 2.4 GHz | external antenna via module U.FL | [S/B] |
| JTAG/SWD | in | debug probe | 3.3 V | 2x5 1.27 mm header | [S/B] |
| UART | bidirectional | debug console | 3.3 V | 4-pin Molex PicoBlade | [S/B] |
| BOOT, EN buttons; PWR and STAT LEDs | misc | boot mode, reset, status | — | tactile switches, LEDs | [S] |

## 3. Power
- USB 5 V and external 5 V both allowed at once; a TPS2116 power mux selects between them [S/B].
- AMS1117-3.3 LDO from 5 V for all logic [S/B]; ESP32-C3 TX peaks ~350 mA [I].
- USBLC6 ESD protection on USB data [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Controller | ESP32-C3 module with external antenna connector, USB-CDC/JTAG | [S] |
| REQ-2 | Isolation | optocoupled relays (Omron G3VM class) for the ATX signals | [S] |
| REQ-3 | Supply | USB or external 5 V, both connectable, power mux | [S] |
| REQ-4 | 3.3 V | LDO from 5 V | [S] |
| REQ-5 | GPIO map | STATUS IO8, PWR button IO0, RST button IO1, PWR state IO3, HDD activity IO10 | [S] |
| REQ-6 | PCB | 4 layers, 76.56 × 25.10 mm, 1.6 mm FR-4, HASL, impedance control (JLC04161H-7628), tented vias, min via 0.3/0.45 mm | [S] |
| REQ-7 | Assembly | JLCPCB economic, top side only | [S] |

## 5. What we care about (in priority order)
1. Isolation between the ESP32 domain and the motherboard front-panel nets: SSR and LED-sense isolation barriers must
   not be bridged by copper or ground [S/I].
2. RF: the module uses an external antenna through U.FL; keep the module's RF area clear per Espressif guidance [S/I].
3. USB full-speed pair with controlled impedance (90 Ω, stack-up given) and ESD at the connector [S/I].
4. Supply: power mux and LDO dissipation (5 V to 3.3 V at ~0.3 A peak is ~0.5 W) [I].

## 6. Constraints
- 4-layer, 76.56 × 25.10 mm, JLC04161H-7628 stack-up with impedance control [S].
- Top-side assembly only; JLCPCB adds tooling holes [S].
- Hardware follows Espressif design rules [S].

## 7. Parts
- Required or named by the source: ESP32-C3 module with U.FL, Omron optocoupled relays, LDO, power mux [S].
- Used by the reference board (free to change): ESP32-C3-WROOM-02U, 4x G3VM-61D1, TPS2116, AMS1117-3.3, USBLC6-2P6,
  G-Switch USB-C, Molex PicoBlade 4-pin [B].

## 8. Open questions and assumptions
- How the LED inputs are sensed (relay-type isolator used as an input) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 76.56 × 25.1 mm, 55 footprints, 49 nets; 18 resistors, 11 capacitors, 2 inductors, 4 diodes, 2 LEDs;
silk "ESP32 ATX Power Controller Revision 2.0.1" plus a fab-characteristics table [B].
