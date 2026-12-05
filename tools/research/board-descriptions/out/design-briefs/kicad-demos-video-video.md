# KiCad video demo: PCI video capture and display card (inferred)

Corpus id: `kicad-demos-video-video` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: thin

## 1. Goal
A KiCad demonstration board [S]. From its parts it is a full-length PCI add-in card for video: a BT812 decoder
digitises analog video (PAL/NTSC, RGB inputs), frames are stored in DRAM SIMMs and FIFO under control of a Xilinx
XC4003 FPGA, an S5933 bridge connects to the PCI bus, and a BT473 RAMDAC plus TDA8501 PAL encoder produce RGB and
composite/Y-C output [B/I]. Success: captures and displays live video through PCI [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| PCI edge | bidirectional | 32-bit PCI bus via S5933 | 33 MHz, 5 V/3.3 V signalling | PCI card edge | [B/I] |
| Video in (RED/GREEN/BLUE_IN, CSYNC, PAL) | in | analog video | 1 Vpp, 75 Ω | BNC/subclick | [B] |
| Video out (RED/GREEN/BLUE_OUT, Y_OUT, C_OUT, CSYNC) | out | analog RGB and Y/C | 0.7-1 Vpp, 75 Ω | BNC/subclick | [B] |

## 3. Power
- +5 V and +3.3 V from the PCI edge [B/I]; filtered analog rail VAA and a reference REF+ for the video converters
  [B]; +5F filtered 5 V [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host bus | PCI | [B/I] |
| REQ-2 | Video standards | PAL (4.433618 MHz subcarrier crystal) | [B] |

## 5. What we care about (in priority order)
1. Analog video: 75 Ω terminated inputs/outputs; VAA and REF+ quiet, separate from digital switching; DAC/ADC grounds
   [I].
2. Memory bus: 32-bit DQ, multiplexed address, RAS/CAS to eight SIMMs, matched loads [B/I].
3. PCI signals: length limits from the edge to the bridge per PCI spec (~1.5 in stub) [I].
4. Clocks: AV9173 clock synthesiser, 10/30 MHz and 4.43 MHz crystals [B].

## 6. Constraints
- PCI full-length card outline and bracket [I].

## 7. Parts
- Used by the reference board (free to change): S5933 PCI bridge, XC4003 FPGA, XC1736A config PROM, BT812, BT253,
  BT473, TDA8501, AV9173, 8× SIMM sockets, 4× 74LS245, 24C16 [B].

## 8. Open questions and assumptions
- Exact signal flow and resolution are inferred from part types only [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 312.04 × 106.68 mm, 189 footprints, 588 nets; 49 resistors, 73 capacitors, 6 inductors [B].
