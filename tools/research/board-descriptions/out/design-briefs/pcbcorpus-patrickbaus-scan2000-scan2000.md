# SCAN2000 SSR v2: solid-state replacement for the Keithley 2000-SCAN / 2000-SCAN-20 multimeter scanner card

Corpus id: `pcbcorpus-patrickbaus-scan2000-scan2000` · Source: https://github.com/PatrickBaus/SCAN2000 @ `41fb4ee67ef8` (CERN-OHL-W-2.0) · Evidence: rich

## 1. Goal
A drop-in scanner card for Keithley bench multimeters (DMM6500, 2000, 2000-20, 2001, 2002, 2010) that switches up to 20
measurement channels to the DMM input using solid-state photo-relays instead of mechanical relays [S]. An iCE40 FPGA
emulates the original card's shift-register protocol in hardware, for both the 10-channel 2000-SCAN and the 20-channel
2000-SCAN-20 [S]. Success: the DMM recognises and drives the card, channels switch cleanly in 2-wire and 4-wire modes,
and the switching path adds negligible offset voltage, leakage or noise to precision measurements [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DMM card connector | bidirectional | supply from the DMM, CLK/DATA/STROBE control, ID, bus signals | logic level; +5 V supply | DIN 41612 2×16 right-angle (card edge to DMM) and Molex power per README | [S/B] |
| Channel inputs | in | 20 channels HI/LO (IN.HI1-20, IN.LO1-20) | measurement signals; max voltage per DMM card rating (confirm) | 4 × 10-pole 5.08 mm screw terminals | [S/B/A] |
| Input out | out | switched HI/LO to DMM Input terminals | — | 2-pole screw terminal | [S/B] |
| Sense out | out | switched sense HI/LO for 4-wire | — | 2-pole screw terminal | [S/B] |
| Programming | bidirectional | SPI to configuration flash (CRESET, CDONE, SCK, SDI, SDO, CS) | 3.3 V | 2×5 IDC header | [S/B] |
| Jumpers | in | 10/20-channel selection (JP1, JP2) | — | solder jumpers | [S] |

## 3. Power
- Supplied by the DMM through its connector (+5 V) [S/B].
- LDK130 3.3 V LDO and TLV713 1.2 V LDO for the FPGA I/O and core; VPP_2V5 for configuration [B].
- Photo-relay LED drive currents (a few mA each) from FPGA outputs via buffers (74LVC125) [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Compatibility | Keithley 2000-SCAN (10 ch) and 2000-SCAN-20 (20 ch) protocols | [S] |
| REQ-2 | Switches | solid-state relays (TLP3558A photo-relays, 44 on board) | [S/B] |
| REQ-3 | Protocol engine | iCE40 FPGA (HX1K) with SPI configuration flash | [S/B] |
| REQ-4 | Modes | 2-wire and 4-wire (sense) operation | [S] |
| REQ-5 | Configuration | JP1/JP2 select 10 or 20 channels | [S] |
| REQ-6 | Fab | FR-4, 1.57 mm, ENIG (silk manufacturing note) | [B] |

## 5. What we care about (in priority order)
1. Measurement integrity of the switched analog paths: low thermal EMF (symmetric HI/LO paths, copper only, no
   temperature gradients across relay terminals), low leakage (clean spacing and guard between channels and to logic),
   matched HI/LO routing [I].
2. Isolation: the measurement side floats relative to the DMM logic ground (GND vs GND1); the photo-relays are the
   isolation barrier, so keep logic copper away from channel copper with creepage per the card's voltage rating [B/I].
3. Channel-to-channel and HI-to-LO spacing for the rated input voltage (Keithley cards are rated around 110-125 V;
   confirm) [A].
4. Logic side: FPGA clock (16 MHz oscillator) and control lines kept away from the analog channels [B/I].

## 6. Constraints
- Card outline and connector fixed by the Keithley scanner slot (fits the DMM's rear option slot) [S/I].
- Screw terminals for channel and output wiring; Keithley CA-109A leads to the DMM terminals [S].
- Drawn on a 10 mil grid; stackup JLC04161H-7628 or PCBWay equivalent [B].

## 7. Parts
- Required or named by the source: iCE40 FPGA, SPI flash, solid-state relays [S].
- Used by the reference board (free to change): ICE40HX1K-TQ144, W25Q16JV flash, 44 × TLP3558A photo-relays,
  LDK130-3.3 and TLV713-1.2 LDOs, 74LVC125 buffer, 16 MHz oscillator, Phoenix 5.08 mm terminals, DIN 41612 connector [B].

## 8. Open questions and assumptions
- Maximum channel voltage and current rating of the replacement card [A].
- Thermal EMF / offset target [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 228.6 × 68.58 mm, 157 footprints, 233 nets; 62 resistors, 24 capacitors, 1 diode, 1 LED [B].
