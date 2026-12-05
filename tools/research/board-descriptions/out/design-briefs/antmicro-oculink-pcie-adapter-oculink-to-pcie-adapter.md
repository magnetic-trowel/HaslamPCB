# Antmicro OCuLink to PCIe adapter: OCuLink x4 cable to an x16 PCIe card slot with local power

Corpus id: `antmicro-oculink-pcie-adapter-oculink-to-pcie-adapter` · Source: https://github.com/antmicro/oculink-pcie-adapter @ `6dbb2afa5311` (Apache-2.0) · Evidence: rich

## 1. Goal
An adapter that receives a 4-lane PCIe link over an OCuLink cable (from Antmicro's Jetson Orin baseboard) and presents
it on an x16 PCIe card slot, so a standard PCIe add-in card can be used off-board [S]. The card is powered locally from
USB-C Power Delivery, an EPS-12V connector or a Molex Nano-Fit input, and an optional on-board clock generator supports
SRIS and SRNS clocking [S]. Success: x4 link trains at full rate with a dual-slot card fitted, and the card gets 12 V
and 3.3 V from any of the three sources [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| OCuLink x4 | bidirectional | PCIe x4 TX/RX, REFCLK, PERST#, WAKE#, CPRSNT#, I2C | PCIe Gen3/4 class, 8-16 GT/s [A] | Amphenol OCuLink 4i receptacle | [S/B] |
| PCIe x16 slot | bidirectional | 4 lanes wired, REFCLK, sideband, +12 V, +3.3 V, 3.3 V aux | up to 75 W slot power | vertical x16 edge-card connector | [S/B] |
| USB-C PD | power in | PD sink negotiating up to 20 V | up to 100 W [I] | USB-C receptacle | [S/B] |
| EPS-12V | power in | 12 V | up to ~8 A [I] | Molex Mini-Fit Jr 2x4 | [S/B] |
| Nano-Fit | power in | DC input | — | Molex Nano-Fit 1x2 | [S/B] |
| LEDs | out | status | — | 3 LEDs | [B] |

## 3. Power
- Three inputs ORed by LTC4412 ideal-diode controllers onto VIN [B].
- USB-C PD sink controller (CYPD3177) negotiates a contract within VBUS_MIN/VBUS_MAX and enables VBUS [B].
- 12 V rail: SIC477 synchronous buck (12V_SW, 12V_FSW sets frequency, ILIM, soft start) from a higher PD voltage, or
  pass-through from EPS-12V [B/I].
- 3.3 V rail: TPS56C230 synchronous buck (up to 12 A) for slot +3.3 V and 3.3 V aux [B/I].
- Clock: DSC557-03 PCIe clock generator (100 MHz HCSL) for the SRNS/SRIS option; selectable against the host clock from
  the cable [S/B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Link | PCIe x4 via OCuLink, presented on x16 edge slot | [S] |
| REQ-2 | Power sources | USB-C PD, EPS-12V, Molex Nano-Fit | [S] |
| REQ-3 | Clocking | optional on-board clock generator for SRIS and SRNS | [S] |
| REQ-4 | Mechanics | outline suited to dual-slot PCIe cards | [S] |
| REQ-5 | Host | Antmicro Jetson Orin baseboard OCuLink expansion | [S] |

## 5. What we care about (in priority order)
1. PCIe x4 lanes and REFCLK from OCuLink to the slot: 85 Ω differential, tight intra-pair skew, AC-coupling caps on TX
   where required, minimal via stubs, continuous reference plane [B/I].
2. Reference-clock selection: host clock (via cable) vs on-board generator through a mux/buffer, both 100 MHz HCSL
   pairs kept short [B/I].
3. Power path and converters: two bucks delivering up to ~66 W (12 V at 5.5 A) and 10 W (3.3 V at 3 A) to the slot;
   hot loops and switch nodes (12V_SW, 3V3_SW) kept away from PCIe lanes [I].
4. ORing and PD front end: input currents up to ~5-8 A; ideal-diode MOSFETs dissipate little but carry full current
   [I].
5. Sideband reset/wake/presence logic (74AUP2G132) and I2C bridging [B].

## 6. Constraints
- Outline optimised for dual-slot PCIe cards [S].
- Designed in KiCad 9 [S].

## 7. Parts
- Required or named by the source: OCuLink x4 connector, x16 PCIe slot [S].
- Used by the reference board (free to change): CYPD3177 PD sink, 3x LTC4412 ORing controllers, SIC477 buck,
  TPS56C230 buck, DSC557-03 clock generator, 74AUP2G132, Amphenol OCuLink and slot connectors, Molex Mini-Fit Jr and
  Nano-Fit, GCT USB-C [B].

## 8. Open questions and assumptions
- PCIe generation targeted [A].
- Maximum slot power supported from each source [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 58.0 × 135.0 mm, 165 footprints, 198 nets; 58 resistors, 44 capacitors, 2 inductors, 12 diodes,
3 LEDs, 9 transistors; silk "OCuLink to PCIe adapter Rev. 1.0.0 7/2025" [B].
