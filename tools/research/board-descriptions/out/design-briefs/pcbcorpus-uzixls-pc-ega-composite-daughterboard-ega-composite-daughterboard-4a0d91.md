# EGA composite daughterboard: PAL and NTSC composite video encoder for an EGA card's feature connector

Corpus id: `pcbcorpus-uzixls-pc-ega-composite-daughterboard-ega-composite-daughterboard-4a0d91` · Source: https://github.com/UzixLS/pc-ega-composite-daughterboard @ `107837cf62a4` (MIT) · Evidence: rich

## 1. Goal
Let a vintage PC's EGA video card drive a TV: the board plugs onto the card's feature connector, takes the digital
RGBI video and syncs, and encodes composite video (CVBS) on two RCA jacks, one NTSC and one PAL, using two AD724
encoders [S/B]. The card must run a CGA-compatible mode [S]. Success: stable colour composite picture on PAL and NTSC
TVs in CGA modes [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| EGA feature connector | in | digital R0/R1, G0/G1, B0/B1 (RGBI), HSYNC, VSYNC, +5V | TTL, ~14-16 MHz pixel rate [I] | 2x16 0.1 in header | [S/B] |
| CVBS NTSC | out | composite video | 1 Vpp into 75 Ω | RCA jack (existing on the card) [S] | [S/B] |
| CVBS PAL | out | composite video | 1 Vpp into 75 Ω | RCA jack | [S/B] |
| JP1, JP2 | in | RGBI vs RrGgBb mode; separate vs composite sync (test) | — | jumpers | [S] |

## 3. Power
- +5V from the feature connector; +5VA filtered (inductor) analog supply for the AD724s [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Outputs | one NTSC and one PAL composite output | [S] |
| REQ-2 | Encoder | AD724 (×2) | [S/B] |
| REQ-3 | Input | EGA feature connector, RGBI | [S] |
| REQ-4 | Subcarrier clocks | 3.579545 MHz (NTSC), 4.433619 MHz (PAL) | [B] |

## 5. What we care about (in priority order)
1. Analog video quality: RGB-to-analog resistor DAC levels into the AD724 inputs, then 75 Ω output drive; keep the
   analog section on +5VA and a quiet ground [I].
2. Subcarrier crystals at each AD724: chroma accuracy and freedom from digital coupling [I].
3. Digital TTL video and sync lines from the feature connector through the ATF16V8 logic (RGBI mapping) [B/I].

## 6. Constraints
- Daughterboard mounts on the EGA card's feature connector; size limited by the card [S/I].
- Fab limits stated on silk: 0.2 mm clearance and track, 0.4 mm hole, 0.2 mm annular ring [B].
- Two layers [B].

## 7. Parts
- Required or named by the source: AD724 [S].
- Used by the reference board (free to change): 2× AD724, ATF16V8 PLD, 3.579545 and 4.433619 MHz crystals [B].

## 8. Open questions and assumptions
- How the board reaches the card's RCA jacks (wire or connector) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 47.5 × 44.3 mm, 48 footprints, 64 nets; 22 resistors, 17 capacitors, 1 inductor; title
EGA-COMPOSITE-DAUGHTERBOARD rev A [B].
