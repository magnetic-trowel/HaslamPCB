# kimχ micro: compact i.MX8M Mini single-board computer with mini PCIe, USB-C power and battery charging

Corpus id: `groupgets-kimchi-micro-kimchi-micro` · Source: https://github.com/groupgets/kimchi-micro @ `1afeb30034cc` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
A small embedded Linux SBC aimed at video encode/decode (1080p60 hardware codec) and wireless connectivity [S]. It
hosts a half- or full-size mini PCIe card (Wi-Fi, LTE, LoRa), a full-featured USB-C port that can source and sink
power and charge a battery, and high-density expansion connectors with an add-on module specification plus a Qwiic
port [S]. Success: boots Linux from eMMC/SD, runs LPDDR4 reliably, powers a mini PCIe radio, and runs from USB-C or
a single-cell battery [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional + power | USB 2.0 data, VBUS sink and source (PD via TCPC) | USB 2.0 HS 90 Ω; 5-20 V sink [A] | USB-C | [S/B] |
| Battery | bidirectional | single-cell Li-ion with fuel gauge and protector | 3.0-4.2 V | JST PH 2-pin | [B/I] |
| Mini PCIe | bidirectional | PCIe Gen2 x1 + USB [I], 3.3 V up to ~2.75 A peak for radios [I] | 5 Gb/s 85-100 Ω | mini PCIe socket | [S/B] |
| Expansion ×2 | bidirectional | MIPI CSI camera (4 lanes), MIPI DSI display (4 lanes), RGMII Ethernet, UARTs, SDIO | MIPI D-PHY 1.5 Gb/s/lane, 100 Ω | Hirose DF40 60-pin | [S/B] |
| Qwiic | bidirectional | I2C | 3.3 V | JST SH 4-pin | [S/B] |
| microSD | bidirectional | storage | SD UHS (1.8/3.3 V switching) | microSD socket | [B] |
| Debug | bidirectional | JTAG, UART | 1.8/3.3 V | 2x5 1.27 mm, JST SH 6 | [B] |
| Buttons, RGB LED | in/out | user/boot | — | 3 switches, LED | [B] |

## 3. Power
- Sources: USB-C VBUS (sink), single Li-ion cell [S/B].
- Charger: MP2636 (switch-mode charger with boost, so the board can source 5 V on USB-C), NX20P3483 VBUS power
  switch, PTN5110 USB-PD TCPC [B/I]; BQ27426 fuel gauge and BQ29702 protector on the cell [B].
- PMIC: BD71847 (ROHM PMIC for i.MX8M Mini: multiple bucks for SoC core/DRAM/IO, LDOs; ~2 MHz class switching,
  confirm) [B/I]; NCP133 LDO; MIC94164 load switches (e.g. mini PCIe 3.3 V) [B].
- Loads: SoC ~2-4 W, LPDDR4, mini PCIe radio up to several watts [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Application processor | NXP i.MX8M Mini (1080p60 encode/decode) | [S] |
| REQ-2 | Mini PCIe | half or full-size card | [S] |
| REQ-3 | USB-C | power source and sink, battery charging and power | [S] |
| REQ-4 | Expansion | high-density connectors + add-on module spec; Qwiic | [S] |
| REQ-5 | Memory | LPDDR4 dual channel (MT53E256M32D2) | [B] |
| REQ-6 | Storage | eMMC (SDINBDG4-8G) and microSD | [B] |

## 5. What we care about (in priority order)
1. LPDDR4: two 16-bit channels (A/B) at up to ~3200 MT/s; DQ/DQS/DMI byte-lane matching, CA/CK matching, 40 Ω SE /
   80 Ω diff class, ZQ resistors, tight PDN; dense BGA-to-BGA routing on a fine-pitch stackup [B/I].
2. SoC BGA (i.MX8M Mini, 0.5 mm pitch) fan-out with via-in-pad or microvias and PMIC rail decoupling [B/I].
3. PMIC and charger switch nodes (BD71847 bucks, MP2636 SW) near the SoC and DRAM: hot loops, inductor fields, and
   current to SoC core rails [B/I].
4. High-speed pairs: PCIe TX/RX/CLK to mini PCIe (100 Ω, AC coupled), MIPI CSI/DSI 4-lane pairs (100 Ω) to the DF40
   expansion connectors, USB 2.0 pair (90 Ω) [B/I].
5. eMMC HS400 and SD UHS buses: length matched to CLK, series termination [B/I].
6. Battery path currents (charge ~1-2 A [A]) and fuel-gauge sense resistor (CSP) as a Kelvin measurement [B/I].
7. Mini PCIe radio near antenna feeds; card's 3.3 V supply transient (peaks) [I].

## 6. Constraints
- Very small SBC; mini PCIe card mechanics (mounting standoff, card overhang) set the outline [S/I].
- Fine stackup stated on the board: thin dielectrics (3 mil FR4 L1-L2, 0.33 oz plated outer copper) — HDI class [B].
- Work in progress, not production-ready [S].

## 7. Parts
- Required or named by the source: i.MX8M Mini; mini PCIe socket; USB-C; Qwiic connector [S].
- Used by the reference board (free to change): MT53E256M32D2DS LPDDR4, SDINBDG4-8G eMMC, BD71847MWV, MP2636GR-P,
  NX20P3483UK, PTN5110NHQZ, BQ27426, BQ29702, MIC94164 ×2, NCP133, 24C32 EEPROM, Hirose DF40 60-pin ×2, GCT USB4110,
  TE 1775838 mini PCIe [B].

## 8. Open questions and assumptions
- USB-PD power levels for sink and source [A].
- Battery capacity and charge current [A].
- Ethernet PHY lives on an add-on (RGMII routed to expansion) [I].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 65.0 × 32.0 mm, 311 footprints, 393 nets; 70 resistors, 173 capacitors, 8 inductors, 5 diodes,
2 LEDs; silk includes a stackup table (0.33 oz outer plated to 1 oz, 3 mil FR4, 1/1 oz inner) [B].
