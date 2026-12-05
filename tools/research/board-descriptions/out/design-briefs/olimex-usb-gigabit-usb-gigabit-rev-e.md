# Olimex USB-GIGABIT rev E: USB 3.0 to gigabit Ethernet dongle

Corpus id: `olimex-usb-gigabit-usb-gigabit-rev-e` · Source: https://github.com/OLIMEX/USB-GIGABIT @ `e30a671f8452` (CERN-OHL-1.2) · Evidence: partial

## 1. Goal
A stick-type network adapter that plugs into a USB port (1.1 to 3.0) and gives a 10/100/1000 Mbit Ethernet link, up to
~950 Mbit/s on USB 3.0 [S]. It fits a plastic case [S]. Success: full gigabit throughput on USB 3.0 and correct
fallback on USB 2.0 hosts [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB plug | bidirectional / in | USB 3.0 SuperSpeed TX/RX + USB 2.0 D±, VBUS | 5 Gbit/s, 90 Ω diff; 5 V ≤ 900 mA | USB 3.0 Type-A male | [S/B] |
| Ethernet MDI (M0-M3) | bidirectional | 1000BASE-T four pairs | 100 Ω diff | RJ45 with integrated gigabit magnetics (TM211Q01FM22 / LPJG16402AQNL) | [B] |
| LEDs | out | link/activity | — | LED0-2 nets | [B] |

## 3. Power
- VBUS 5 V from USB [B]; SY8089 buck to +3V3 [B]; RTL8153 internal regulator provides the core rail (V12, ~1.2 V) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host interface | USB 1.1/2.0/3.0 | [S] |
| REQ-2 | Network | 10/100/1000 Mbit Ethernet | [S] |
| REQ-3 | Throughput | up to 950 Mbit/s on USB 3.0 | [S] |
| REQ-4 | Assembly | all components on the top side | [S] |
| REQ-5 | Enclosure | fits the existing plastic box | [S] |

## 5. What we care about (in priority order)
1. USB 3.0 SuperSpeed pairs: 5 Gbit/s, 90 Ω differential, AC coupling caps on TX, short and matched from plug to the
   RTL8153 [B/I].
2. Gigabit MDI pairs: 4 × 100 Ω differential to the magjack [B/I].
3. USB 2.0 D± 90 Ω [B].
4. Buck converter switch node away from the SuperSpeed pairs and the 25 MHz crystal [I].
5. Mechanical strength of the USB plug (board enlarged for this) [S].

## 6. Constraints
- All parts on top [S]; board outline set by the plastic box [S].

## 7. Parts
- Required or named by the source: none by part number [S].
- Used by the reference board (free to change): Realtek RTL8153, SY8089 buck, 93LC46 EEPROM, 25 MHz crystal, USB 3.0 A plug,
  TM211Q01FM22 (LPJG16402AQNL) RJ45 magjack [B].

## 8. Open questions and assumptions
- None beyond confirming the magjack fits the plastic case outline [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 51.5 × 19.0 mm, 59 footprints, 51 nets; 15 resistors, 25 capacitors, 1 inductor [B].
