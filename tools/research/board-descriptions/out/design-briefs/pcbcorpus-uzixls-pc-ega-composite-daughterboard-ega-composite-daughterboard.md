# EGA composite daughterboard: NTSC and PAL composite video encoder for an EGA card's feature connector

Corpus id: `pcbcorpus-uzixls-pc-ega-composite-daughterboard-ega-composite-daughterboard` · Source: https://github.com/UzixLS/pc-ega-composite-daughterboard @ `107837cf62a4` (MIT) · Evidence: rich

## 1. Goal
A retro-computing add-on that plugs onto the feature connector of a PC EGA video card and encodes its CGA-compatible
digital RGBI video into composite (CVBS) video, so the card can drive a TV through the two RCA jacks most EGA cards
leave unused [S]. One RCA output carries NTSC, the other PAL [S]. Success: a stable colour picture on a TV in CGA
modes (EGA high-res and CGA artefact colours are not supported) [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| EGA feature connector | in | digital RGB (R0/R1, G0/G1, B0/B1), HSYNC, VSYNC, 14.318 MHz clock, +5 V | TTL; pixel clock ~14 MHz | 2×16 2.54 mm header | [S/B] |
| NTSC CVBS | out | composite video to the card's RCA jack | 1 V p-p into 75 Ω | via feature connector | [S/I] |
| PAL CVBS | out | composite video to the card's other RCA jack | 1 V p-p into 75 Ω | via feature connector | [S/I] |
| Jumpers | in | JP1 RGBI vs RrGgBb; JP2 separate vs composite sync | — | jumpers | [S] |

## 3. Power
- +5 V from the EGA card; filtered analog +5VA for the encoders [B/I].
- Two AD724 encoders draw ~30-40 mA each (confirm) [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Outputs | one NTSC and one PAL composite | [S] |
| REQ-2 | Encoder | Analog Devices AD724 (×2) | [S/B] |
| REQ-3 | Colour mode | RGBI by default; RrGgBb test mode via JP1 | [S] |
| REQ-4 | Sync | separate sync by default; composite sync test mode via JP2 | [S] |
| REQ-5 | Subcarrier clock | 3.579545 MHz crystal option, or 14 MHz clock from the EGA card (preferred) | [B] |

## 5. What we care about (in priority order)
1. Analog RGB levels into the AD724s: resistor DACs from the PLD (ATF16V8) form the 0.7 V analog RGB; resistor
   accuracy and clean ground set colour accuracy [B/I].
2. Composite outputs: 75 Ω source-terminated video lines; keep them away from digital clock edges [I].
3. Subcarrier clocks: 3.579545 MHz (NTSC) and 4.433619 MHz (PAL) crystals or the 14 MHz card clock; short traces,
   guarded from the video outputs [B/I].
4. Analog supply +5VA filtered from digital +5 V [B/I].

## 6. Constraints
- Mounts on the EGA feature connector of an ISA video card [S].
- Silk states 2 layers, 44.3 × 47.5 mm, 1.6 mm thick [B].
- Silk note: CGA monitor mode must be enabled on the card [B].

## 7. Parts
- Required or named by the source: AD724 encoder [S].
- Used by the reference board (free to change): ATF16V8 PLD, 3.579545 MHz and 4.433619 MHz crystals [B].

## 8. Open questions and assumptions
- Whether CVBS output is returned through the feature connector or a separate cable to the card's RCA jacks [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 47.5 × 44.3 mm, 51 footprints, 65 nets; 25 resistors, 17 capacitors [B].
