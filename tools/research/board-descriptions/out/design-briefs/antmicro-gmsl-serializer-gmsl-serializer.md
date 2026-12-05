# Antmicro GMSL serializer board: MIPI CSI-2 camera to GMSL2 coax link with power over coax

Corpus id: `antmicro-gmsl-serializer-gmsl-serializer` · Source: https://github.com/antmicro/gmsl-serializer @ `58641df7b331` (Apache-2.0) · Evidence: rich

## 1. Goal
A camera-side board that takes 4-lane MIPI CSI-2 video from Antmicro's 50-pin FFC camera interface and sends it over a
single GMSL2 coaxial cable, from which the board also takes its power [S]. Used to put cameras at a distance from the
processing unit (vehicles, robots) [I]. Success: error-free GMSL2 link at full rate and stable power drawn through the
PoC filter [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Camera FFC | in | 4-lane CSI-2 (D0-D3 + CLK), two camera I2C buses, GPIO, camera power | D-PHY up to 2.5 Gbit/s per lane class [I], 100 Ω diff | 50-pin FFC (Antmicro Dual Camera) | [S/B] |
| GMSL2 coax (SIO_P) | out / in | serial video forward channel, control back channel, power over coax | 3 or 6 Gbit/s forward [I], 50 Ω single-ended; +12 V PoC [B/I] | FAKRA | [S/B] |
| Config | in | CFG0/CFG1 strap resistors | analog levels | — | [B] |
| LEDs | out | rail status | — | 5 LEDs | [B] |

## 3. Power
- +12 V from the coax via a PoC filter (inductor network separating DC from the GHz signal) [S/B].
- Three AP62301 buck converters (≈ 3 A class, ~2.2 MHz [I], confirm) make +5V, +3V3, +1V8 [B]; TLV733 LDO makes +1V2
  for the serializer core [B]; REF3012 1.25 V reference (VREF) [B].
- Rails sequenced with EN_x nets [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input | 4-lane MIPI CSI-2 on Antmicro 50-pin Dual Camera FFC | [S] |
| REQ-2 | Output | GMSL2 on a FAKRA connector | [S] |
| REQ-3 | Power | from the GMSL coax via PoC filter | [S] |
| REQ-4 | Serializer | MAX96717 | [B] |

## 5. What we care about (in priority order)
1. GMSL2 coax line: 50 Ω single-ended from the MAX96717 SIO pin through AC coupling to the FAKRA; the PoC inductors hang
   off this line and must not add stubs or parasitic capacitance (impedance discontinuity at multi-GHz) [S/I].
2. PoC filter: inductor chain sized for the board current at 12 V with high impedance over the GMSL band; magnetic parts
   away from each other and from the bucks [I].
3. CSI-2 pairs from FFC to serializer: 100 Ω differential, lanes matched to the clock [B/I].
4. Buck converter switching loops (three converters) near a GHz serial link and the 25 MHz crystal [B/I].
5. Small square module with the connectors on opposite edges [I].

## 6. Constraints
- Designed in KiCad 8 [S].

## 7. Parts
- Required or named by the source: FAKRA connector, 50-pin FFC [S].
- Used by the reference board (free to change): MAX96717 serializer, 3 × AP62301, TLV73312, REF3012, 25 MHz crystal,
  Würth FFC, FAKRA 59S2AQ [B].

## 8. Open questions and assumptions
- PoC voltage range and camera load current [A].
- GMSL2 rate (3 or 6 Gbit/s) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 43.0 × 43.0 mm, 118 footprints, 97 nets; 44 resistors, 33 capacitors, 7 inductors, 5 LEDs; silk
"GMSL Serializer Rev. 1.1.1 11/2024" [B].
