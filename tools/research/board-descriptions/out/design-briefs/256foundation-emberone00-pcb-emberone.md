# emberOne/00: 100 W, 12-ASIC open-source Bitcoin mining hashboard

Corpus id: `256foundation-emberone00-pcb-emberone` · Source: https://github.com/256foundation/emberone00-pcb @ `b21b32ca4971` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A hashboard carrying twelve Bitmain BM1362 ASICs (from the Antminer S19j Pro) that hashes Bitcoin at about 3.5 TH/s
from a 12-24 V supply at around 100 W [S]. It is controlled from a separate USB-connected control board; an on-board
RP2040 bridges USB to the ASIC serial chain [S]. Hobbyists can hand-build it [S]. Success: all twelve ASICs enumerate
and hash at the target rate, the stacked supply domains stay balanced, and the board stays within thermal limits under
a heatsink [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | power in | board supply | 12-24 V, ~100 W (4-8 A) | screw terminals and power tabs | [S/B] |
| USB-C | bidirectional | control board link via RP2040 USB-serial | USB 2.0 full speed | USB-C receptacle | [S/B] |
| Coax | in/out | MMCX coaxial connector (clock or signal) | — | MMCX | [B] |
| Status LED | out | SK6812 RGB | — | on board | [B] |

## 3. Power
- Input 12-24 V [S].
- Main converter: LM25119 dual-phase synchronous buck controller (two power stages, SW1/SW2) making the chain supply
  [B]; output voltage trimmed by a DS4432 current DAC on the feedback node, so firmware sets the voltage [B/I].
- The twelve ASICs are arranged in series-stacked voltage domains (three domains: 0V8-0..2, 1V2-0..2, GND0..2), so the
  buck output is several times one ASIC's core voltage and each domain's ground is the next domain's supply [B/I].
- Per-domain I/O rails: 12x MCP1824 1.2 V and 12x MCP1824 0.8 V LDOs referenced to each domain [B].
- Logic: TLV1117LV 3.3 V LDO for the RP2040 and flash; 5 V and 3.6 V rails [B].
- Two TMP1075 temperature sensors [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | ASIC | Bitmain BM1362 (AA, AB, AC or AD variants) | [S] |
| REQ-2 | Hash rate | ~3.5 TH/s | [S] |
| REQ-3 | Power | ~100 W | [S] |
| REQ-4 | Input voltage | 12-24 V DC | [S] |
| REQ-5 | Control | separate USB-connected control board; on-board RP2040 USB-serial bridge | [S] |
| REQ-6 | Assembly | hand-buildable | [S] |

## 5. What we care about (in priority order)
1. High-current chain supply: ~100 W from the two-phase buck at several volts into the stacked ASIC domains (~20-30 A
   [I]); each phase's input hot loop and switch node, wide planes into the first domain and out of the last [B/I].
2. Domain stacking: each domain's ground floats at a different DC potential; domains need their own plane islands,
   inter-domain current flows ASIC-to-ASIC, and signals crossing domains are capacitively or level coupled [B/I].
3. Heat: ~8 W per ASIC, removed through a heatsink; board copper spreads heat; TMP1075 sensors must see the hot spots
   [I].
4. ASIC serial chain (CI/RO, BI, CLKI, NRSTI) crossing domains: clean clock edges, consistent coupling between
   domains [B/I].
5. Voltage-setting loop: DS4432 injecting into the LM25119 feedback node, kept quiet and away from SW nodes [B/I].
6. USB full-speed pair and RP2040 QSPI flash, 12 MHz crystal [B/I].

## 6. Constraints
- Heatsink over the ASICs (assumed one side) [A].
- Power entry by screw terminals and solder power tabs [B].

## 7. Parts
- Required or named by the source: 12x Bitmain BM1362; RP2040 [S].
- Used by the reference board (free to change): LM25119 dual buck controller, DS4432 current DAC, 24x MCP1824 LDOs,
  2x TMP1075, SN74AVC4T774 translator, TLV1117LV33, W25Q16JV flash, SK6812 LED, GCT USB-C, MMCX connector [B].

## 8. Open questions and assumptions
- Number of ASICs per domain and the chain supply voltage (12 ASICs in three domains suggests 4 per domain) [A].
- Purpose of the MMCX connector [A].
- Switching frequency of the LM25119 stage [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 128.0 × 128.0 mm, 395 footprints, 365 nets; 108 resistors, 155 capacitors, 2 inductors, 2 diodes,
4 transistors [B].
