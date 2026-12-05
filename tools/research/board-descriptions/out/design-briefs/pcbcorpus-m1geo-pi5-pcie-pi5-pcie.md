# Pi5 PCIe breakout: Raspberry Pi 5 FPC PCIe x1 to a standard PCIe x1 slot

Corpus id: `pcbcorpus-m1geo-pi5-pcie-pi5-pcie` · Source: https://github.com/m1geo/Pi5_PCIe @ `3047c9f160ee` (MIT) · Evidence: partial

## 1. Goal
A quick test board that takes the Raspberry Pi 5's PCIe x1 link from its FPC connector and presents it on a standard
PCIe x1 card slot, built while reverse-engineering the Pi 5's PCIe pinout [S]. Users are hobbyists experimenting with
PCIe peripherals on the Pi 5. Success: a PCIe card enumerates and the link trains at Gen2 (5 GT/s) [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Pi 5 PCIe FPC | bidirectional | TX/RX pair, 100 MHz REFCLK, PERST#, CLKREQ#, WAKE#, power/detect | PCIe Gen2 x1 (Gen3 unofficial) [I] | 16-pin 0.5 mm FPC | [S/B] |
| PCIe x1 slot | bidirectional | add-in card: lanes, clock, sideband, SMBus, +12 V, +3.3 V, 3.3 V aux | up to 25 W slot [I] | PCIe x1 edge-card socket | [B] |
| 12 V input | power in | slot 12 V and source for 3.3 V | 12 V | barrel jack | [B] |
| LEDs | out | power / status | — | 2 LEDs | [B] |

## 3. Power
- 12 V from a barrel jack feeds the slot +12 V and a Mini360 buck module that makes 3.3 V (and filtered +3.3VA) [B].
- 5 V net present (from the Pi FPC or a regulator) [B/A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host | Raspberry Pi 5 PCIe FPC connector | [S] |
| REQ-2 | Card interface | PCIe x1 slot | [B] |
| REQ-3 | Stackup | controlled impedance, JLC04161H-7628 | [B] |

## 5. What we care about (in priority order)
1. PCIe TX, RX and REFCLK pairs: 85-100 Ω differential on the stated stackup, short, matched, AC caps on TX, no stubs
   [B/I].
2. Buck module switch noise kept away from the PCIe pairs [I].
3. Sideband reset/clock-request logic (PERST#, CLKREQ#) correct for card power-up [B/I].

## 6. Constraints
- Board described by its authors as a crude test board [S].

## 7. Parts
- Used by the reference board (free to change): Mini360 buck module, Amphenol PCIe x1 socket, Würth 16-pin FPC
  connector, barrel jack [B].

## 8. Open questions and assumptions
- Pinout follows the authors' reverse engineering; official Raspberry Pi documentation should be checked [S].
- 3.3 V current available to the card [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 50.0 × 50.0 mm, 54 footprints, 29 nets; 15 resistors, 20 capacitors, 3 diodes, 2 LEDs, 1 transistor;
title block rev 0.4, silk "Ver 0.99 15 Nov 2023" [B].
