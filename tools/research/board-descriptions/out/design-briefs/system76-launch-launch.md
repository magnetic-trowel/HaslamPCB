# System76 Launch: configurable mechanical keyboard with an integrated USB 3.2 Gen 2 hub

Corpus id: `system76-launch-launch` · Source: https://github.com/system76/launch @ `04dc963adad4` (GPL-3.0-only) · Evidence: rich

## 1. Goal
The main PCB of a full-size configurable mechanical keyboard with hot-swap MX-compatible switches, a per-key RGB LED,
full n-key rollover and QMK firmware, built into a milled aluminium chassis [S]. It also acts as a dock: one USB-C
upstream to the computer and two USB-C plus two USB-A downstream ports at USB 3.2 Gen 2 (10 Gbit/s shared) [S]. Success:
every key reads independently, LEDs are individually controllable, and the hub passes 10 Gbit/s on all ports [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Upstream USB-C (UP_) | bidirectional / in | host link and power | USB 3.2 Gen 2 10 Gbit/s + USB 2.0; VBUS 5 V | USB-C receptacle | [S/B] |
| Downstream USB-C × 2 (CL_, CR_) | bidirectional / out | hub ports, Type-C with PD/CC control (PTN5110) and SuperSpeed mux (CBTL02043) | 10 Gbit/s; VBUS switched | USB-C receptacles | [S/B] |
| Downstream USB-A × 2 (AL_, AR_) | bidirectional / out | hub ports | 10 Gbit/s; VBUS via AP22811 current-limit switches | USB 3 Type-A | [S/B] |
| Key matrix | in | 14 columns × 12 rows, diode per key | low speed scan | hot-swap MX sockets | [S/B] |
| RGB LEDs | out | one per switch, chain (LED net) | serial LED data | per key | [S/B] |
| Ten-key extension | bidirectional | optional numpad detect / LEDs | — | AFC07 20-pin FFC | [B] |
| Debug | in | RP2040 SWD | — | Tag-Connect and header | [B] |
| Boot switch | in | firmware update | — | tactile switch | [B] |

## 3. Power
- VBUS 5 V from the upstream port [B].
- TLV62585 bucks: 3.6 V (SW3V6/FB3V6) and 1.1 V (SW1V1/FB1V1, hub core) [B]; LP5907 3.3 V LDO; RP2040 internal 1.1 V
  core (VCORE) [B].
- Downstream VBUS through current-limited switches (AP22811, ~1-2 A class) [B/I]; USBLC6 ESD on data lines [B].
- Per-key RGB LEDs: total current can reach ~1 A+ at full white; firmware limits brightness [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Switches | hot-swap sockets for any MX-compatible RGB switch | [S] |
| REQ-2 | Rollover | diode on every matrix intersection (NKRO) | [S] |
| REQ-3 | Lighting | independent RGB LED per switch | [S] |
| REQ-4 | Firmware | QMK on the controller (RP2040 on this rev) | [S/B] |
| REQ-5 | Hub | USB 3.2 Gen 2, 1 upstream USB-C, 2 USB-C + 2 USB-A downstream | [S] |
| REQ-6 | Chassis | milled aluminium; ports and holes fixed by the chassis model | [S] |
| REQ-7 | Fabrication | IPC-A-600 Class II, RoHS, Shengyi S1000-2, controlled impedance | [B] |

## 5. What we care about (in priority order)
1. USB 3.2 Gen 2 pairs (10 Gbit/s) between USB7206 hub, Type-C muxes and connectors: 85-90 Ω differential, AC coupling
   on TX, tight skew, minimal vias and stubs, short lengths; board fab notes call for controlled impedance [S/B/I].
2. USB 2.0 pairs on every port (90 Ω), plus ESD at each connector [B/I].
3. Buck converters (TLV62585, ~1.5 MHz class, confirm) switch nodes away from the SuperSpeed lanes and the hub crystal [I].
4. Key matrix and switch sockets on a fixed keyboard grid (19.05 mm pitch class) set by the plate and chassis [S/I].
5. LED power distribution: per-key LEDs need a low-impedance supply across a 300 mm wide board [I].

## 6. Constraints
- Board shape and keys follow the Launch layout in the aluminium chassis; connector and port positions fixed by chassis
  machining [S].
- Fab notes: 4-layer, S1000-2, outer copper ≥ 33.4 µm finished, black LPI mask, IPC Class II [B].

## 7. Parts
- Required or named by the source: MX-compatible RGB switches in sockets [S].
- Used by the reference board (free to change): Microchip USB7206 hub, RP2040 + W25Q16 flash, 3 × PTN5110 Type-C port
  controller, 3 × CBTL02043 mux, AP22811 power switches, TLV62585, LP5907, USBLC6-2, Amphenol USB-C, CnC USB3-A [B].

## 8. Open questions and assumptions
- Downstream port power budget [A].
- LED type and data chain count [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 299.0 × 127.0 mm, 385 footprints, 400 nets; 37 resistors, 76 capacitors, 51 diodes; silk "Launch Rev 3.2"
with fabrication notes [B].
