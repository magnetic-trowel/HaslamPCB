# DonConIO: piezo drum-trigger signal conditioning and XIAO RP2040 carrier for a Taiko drum controller

Corpus id: `pcbcorpus-ravinrabbid-doncon2040-donconio` · Source: https://github.com/ravinrabbid/DonCon2040 @ `f6edcc2edcf1` (MIT) · Evidence: rich

## 1. Goal
The I/O board of a DIY Taiko no Tatsujin arcade-style drum controller: four piezo impact sensors (left/right face
"Don", left/right rim "Ka") are conditioned by an analog front end copied from the arcade's V260 SIF board and read by
an external ADC into a Seeed XIAO RP2040, which emulates various console controllers over USB [S]. Success: each hit
is detected reliably with consistent sensitivity per pad and low noise, without crosstalk between pads [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Piezo sensors ×4 | in | Don L/R, Ka L/R (Sensatec GSS-4SA/4SC or generic piezo) | piezo impulses, up to tens of V peak unprotected [I] | JST PH 2-pin ×4 | [S/B] |
| Pad / buttons | in | extra buttons | 3.3 V | JST PH 5-pin | [B] |
| XIAO RP2040 | bidirectional | MCU, USB to console/PC | 3.3 V; USB via the XIAO | 2× 1x7 sockets | [S/B] |
| GPIO / ADC, I2C | bidirectional | expansion, external I2C GPIO | 3.3 V | 2x4 header | [S/B] |

## 3. Power
- +5 V from the XIAO's USB; ±12 V for the op-amps from an A0512S-1WR3 1 W DC-DC module (5 V in, ±12 V out, isolated
  type used as a bipolar supply; ~42 mA per rail [I]) [B]. The module switches at ~100 kHz class [I]: keep its
  output ripple and switching noise away from the piezo inputs and filter the rails at each op-amp [I].
- 3.3 V for the ADC and level shifter; MCP1541 4.096 V voltage reference for the MCP3204 ADC [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | 4 piezo trigger inputs | [S/B] |
| REQ-2 | Conditioning | circuit after the arcade V260 SIF board; mostly through-hole parts | [S] |
| REQ-3 | ADC | external ADC (MCP3204) rather than RP2040 internal ADC (noisy, ~25 mV offset) | [S] |
| REQ-4 | MCU | Seeed XIAO RP2040 | [S] |
| REQ-5 | Gain adjust | per-pad feedback resistor sets amplification | [S] |

## 5. What we care about (in priority order)
1. Analog front end noise: four channels of TL072 amplification, rectification (diodes) and envelope filtering;
   high-gain inputs must stay away from the SPI clock, the XIAO and supply ripple; per-channel decoupling [S/I].
2. Crosstalk between the four channels: separate routing and shared ground return carefully [I].
3. Input protection: piezo peaks are clamped by diodes before the op-amps [B/I].
4. ±12 V module: its switching ripple must not reach the amplifier inputs [I].
5. ADC reference and level shifting: 4.096 V reference quiet, TXB0104 between the 5 V ADC side and 3.3 V MCU [B/I].

## 6. Constraints
- Mostly through-hole parts on purpose (authenticity) [S]; the board is deprecated upstream in favour of an SMD
  "mini" version with better noise [S].
- XIAO RP2040 plugs into sockets [S/B].

## 7. Parts
- Required or named by the source: Seeed XIAO RP2040; external ADC and level shifter (optional) [S].
- Used by the reference board (free to change): 4× TL072, MCP3204, MCP1541 4.096 V reference, TXB0104, A0512S-1WR3
  ±12 V DC-DC module, JST PH connectors, 24 diodes [B].

## 8. Open questions and assumptions
- Sample rate needed (≥ 1 kHz per channel) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 130.81 × 58.42 mm, 106 footprints, 65 nets; 33 resistors, 26 capacitors, 24 diodes; title
"DonCon2040" rev 6 [B].
