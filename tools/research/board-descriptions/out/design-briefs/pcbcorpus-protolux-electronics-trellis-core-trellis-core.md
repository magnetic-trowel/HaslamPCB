# Trellis Core: minimal Allwinner T113-S4 Linux board (Nerves) with eMMC and USB-C

Corpus id: `pcbcorpus-protolux-electronics-trellis-core-trellis-core` · Source: https://github.com/protolux-electronics/trellis_core @ `db4fe71623c1` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A minimum hardware design that boots Linux (Nerves / Elixir) on the Allwinner T113-S4, which has 256 MB DDR3 inside
the package, with eMMC/flash storage and USB-C for power and data [S]. It is a starting point that designers copy into
their own products (e-ink badge, dev kit) [S]. Success: the SoC boots from on-board flash, enumerates over USB, and
the core power rails sequence correctly [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | both | power (5 V) and USB 2.0 OTG data | 480 Mbit/s, 90 Ω; CC pull-downs | USB-C receptacle (USB 2.0) | [S/B] |
| Debug UART | both | console | 3.3 V | pads/header | [B] |
| Buttons | in | reset, FEL/boot select | — | 2 tactile | [B] |
| Board ID | in | strap resistors BOARD_ID_1-3, V_MEASURE | analog | — | [B] |
| LED | out | status | — | 1 LED | [B] |

## 3. Power
- VBUS 5 V; two TLV62569 bucks (2 A, 1.5 MHz [I]) make +3V3 and the 0.9 V core (+0V9); +1V5 for in-package DDR3 and
  +1V8 from the SoC/LDOs [B/I].
- Power-good chaining (3V3_PG, SN74AHC1G08) sequences the rails before reset release [B].
- USBLC6-2 ESD on USB [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SoC | Allwinner T113-S4 (pin-compatible T113-S3) with 256 MB in-package RAM | [S] |
| REQ-2 | Storage | flash up to 8 GB (eMMC on SDC0) | [S/B] |
| REQ-3 | USB | USB-C power and data | [S] |
| REQ-4 | Software | Linux via Nerves (nerves_system_trellis) | [S] |

## 5. What we care about (in priority order)
1. Core and DDR supply integrity: 0.9 V core at up to ~1 A with fast load steps, 1.5 V DRAM supply; bucks' hot loops
   and decoupling at the SoC balls [I].
2. eMMC bus (SDC0, up to 50-100 MHz): short, matched, series termination [B/I].
3. 24 MHz crystal (DXIN/DXOUT) and 32.768 kHz RTC crystal (LXIN/LXOUT) at the SoC, guarded [B/I].
4. USB 2.0 HS pair 90 Ω via ESD to the SoC [I].
5. Power sequencing via power-good logic [B].

## 6. Constraints
- Upstream notes the layout is untested and expected to be adapted; only the schematic is proven [S].
- Protolux logo/trademark must not appear on derivatives [S].

## 7. Parts
- Required or named by the source: Allwinner T113-S4 [S].
- Used by the reference board (free to change): 2× TLV62569P, SN74AHC1G08, ZDSD08GLGEAG 8 GB eMMC/SD NAND, 24 MHz and
  32.768 kHz crystals, USBLC6-2SC6, GT-USB-7010ASV USB-C [B].

## 8. Open questions and assumptions
- Source of the 1.8 V and 1.5 V rails (only two bucks in the part list) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 50.0 × 50.0 mm, 89 footprints, 126 nets; 25 resistors, 44 capacitors, 2 inductors, 1 LED [B].
