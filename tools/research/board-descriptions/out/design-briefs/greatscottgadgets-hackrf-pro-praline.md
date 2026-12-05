# HackRF Pro (Praline): 100 kHz-6 GHz half-duplex software-defined radio peripheral

Corpus id: `greatscottgadgets-hackrf-pro-praline` · Source: https://github.com/greatscottgadgets/hackrf-pro @ `359b98f24513` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A USB software-defined radio that transmits or receives from 100 kHz to 6 GHz, for radio experimenters and security
researchers [S]. It must stay compatible with software and add-on hardware written for HackRF One [S]. Success:
clean receive and transmit across the band (low spurs, good noise figure), stable streaming of baseband samples over
USB, and the same expansion headers as HackRF One [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| RF antenna | both | TX/RX RF | 100 kHz-6 GHz, 50 Ω, TX ~0-15 dBm [I] | edge SMA | [S/B] |
| Clock in / clock out | in / out | 10 MHz reference sync [I] | CMOS/sine, 50 Ω | edge SMA | [B/I] |
| USB | both | host data + bus power | USB 2.0 high speed 480 Mbit/s, 90 Ω; 5 V | USB-C | [B] |
| Expansion headers | both | GPIO, SGPIO, I2S, I2C, ADC, clocks, trigger in/out | 3.3 V | 2× 2x11, 1× 2x13 headers (HackRF One compatible) | [S/B] |
| JTAG | in | MCU debug | 3.3 V | 2x5 1.27 mm | [B] |
| Buttons | in | reset, DFU | — | 2 right-angle tactile | [B] |
| LEDs | out | status | — | 6 LEDs | [B] |

## 3. Power
- Bus powered from USB-C 5 V (~0.5-1 A [I]) through AP22652 current-limited switches (one gates antenna bias /
  RF power, VAA_ENABLE) [B/I].
- Rails +1V2 (FPGA core, 1V2_EN), +2V5 and 3.3 V; RF supply VAA switched; dedicated LDOs for the PLL/VCO (VCCPLL) [B].
- Switching regulators (if used) must be kept far from the RF synthesisers' loop filters and TCXO [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Frequency range | 100 kHz to 6 GHz, TX or RX | [S] |
| REQ-2 | Compatibility | HackRF One software and expansion hardware | [S] |
| REQ-3 | Host interface | USB (high speed) | [B] |
| REQ-4 | RF shielding | shield can over the RF section | [B] |

## 5. What we care about (in priority order)
1. RF signal chain at 50 Ω up to 6 GHz: antenna SMA, switches (MXD8638/MXD8546, GT4227), LNA/PA (BGB741L7), filters
   and mixer path; controlled-impedance coplanar lines with stitched ground, shortest paths, no stubs [I].
2. Isolation between TX and RX paths and between the synthesiser (RFFC5072 mixer/synth with LO up to ~5.4 GHz) and the
   IF transceiver (MAX2831, 2.3-2.7 GHz IF) [B/I]; LO leakage and spurs set dynamic range.
3. Clock purity: TCXO, clock generator (CLK0-7 distribution), PLL loop filters (CPOUT/TUNE) and VCCPLL supplies are
   phase-noise victims; isolate from digital and from switching supplies [B/I].
4. Analog baseband I/Q (RXBB/TXBB, IA/QA/ID/QD, AA_BYPASS) differential pairs into the AFE ADC/DAC (DA0-7 / DD0-9):
   low-noise, matched, kept from the FPGA digital bus [B/I].
5. Digital: FPGA (iCE40-class [A]) to MCU SGPIO parallel sample bus (~20-40 MHz [I]), USB 2.0 HS 90 Ω pair [B/I].
6. Shield frame (Laird BMI-S-230, 50.8 × 38.1 mm) defines the RF area; RF parts inside it [B].

## 6. Constraints
- RF and clock SMAs on a board edge (edge-mount connectors), USB-C on an edge; front-end plate on the enclosure [B].
- Mechanically compatible with HackRF One add-ons (header positions) [S/I].

## 7. Parts
- Used by the reference board (free to change): RFFC5072 mixer/synthesiser, MAX2831 transceiver, 2× BGB741L7ESD
  amplifiers, MXD8638C/MXD8546F/FM8625H/GT4227 RF switches, AFE (ADC/DAC, not named in the summary), LPC MCU (LPC_JTAG),
  FPGA, TCXO, AP22652 switches, Laird shield frame [B].

## 8. Open questions and assumptions
- Exact MCU, FPGA and AFE parts (summary lists only the RF parts) [A].
- TX output power and RX noise figure targets [A].
- Sample rate (HackRF One: 20 Msps; Pro may differ) [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 120.0 × 75.0 mm, 581 footprints, 490 nets; 165 resistors, 211 capacitors, 32 inductors, 12 diodes,
6 LEDs, 12 transistors [B].
