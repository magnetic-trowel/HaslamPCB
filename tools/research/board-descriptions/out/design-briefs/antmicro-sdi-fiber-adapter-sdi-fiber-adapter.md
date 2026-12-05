# Antmicro SDI-Fiber Adapter: bidirectional 3G-SDI to SFP fiber converter

Corpus id: `antmicro-sdi-fiber-adapter-sdi-fiber-adapter` · Source: https://github.com/antmicro/sdi-fiber-adapter @ `e496cd34dfe9` (Apache-2.0) · Evidence: rich

## 1. Goal
A small adapter that carries SDI video from cameras and accessories over optical fiber, extending distance and
improving immunity to interference [S]. It takes SDI on a BNC, reclocks it and sends it to an SDI SFP+ module; a
second unit at the far end converts back to SDI on its output BNC; both directions work at once with a bidirectional
SFP [S]. Success: error-free 3G/HD/SD-SDI in both directions with configuration over I2C, powered from USB-C [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SDI in | in | serial digital video | 3G-SDI 2.97 Gb/s, HD 1.485, SD 270 Mb/s; 75 Ω coax | BNC | [S] |
| SDI out | out | serial digital video | same, 75 Ω, 800 mV | BNC | [S] |
| SFP+ | bidirectional | SDI SFP optical module (e.g. Transwan CSP13F6-11-SDI); TD/RD 100 Ω diff plus control (TX_DISABLE, TX_FAULT, RX_LOS, MOD_ABS, RS0/1, I2C) | 3G (up to 12G with LMH1297) | SFP+ cage + 20-pin connector | [S/B] |
| USB-C | in | power only | 5 V | USB-C receptacle | [S] |
| Config header | bidirectional | I2C (default), SPI (optional, DNP parts) | 3.3 V host, 2.5 V device side | 1x12 2.54 mm header | [S/B] |
| Status LEDs | out | lock, power, etc. | — | 9 LEDs | [B] |

## 3. Power
- 5 V from USB-C via AP22615 current-limited switch (USBC_ISET, USBC_FLG) [S/B].
- Two TPS73801 LDOs make +3V3 (SFP) and +2V5 (LMH0397 supply) [B].
- NTS0102/NTS0104 level shifters between 3.3 V and 2.5 V domains; TPD4E05 ESD on external lines [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | SDI standards | SMPTE ST-424 (3G), ST-292 (HD), ST-259 (SD); 6G/12G with LMH1297 | [S] |
| REQ-2 | SDI devices | 2 × LMH0397 (pin compatible with LMH1297) | [S] |
| REQ-3 | Ports | two BNC (in, out), one SFP+ | [S] |
| REQ-4 | Power | USB-C 5 V | [S] |
| REQ-5 | Config | I2C default, SPI optional | [S] |
| REQ-6 | Outline | 70 × 42 mm | [S] |

## 5. What we care about (in priority order)
1. 75 Ω SDI paths from BNC to LMH0397 (and the AC-coupling and return-loss network): impedance continuity at the BNC
   launch and under pads (ground cutouts) sets return loss, which SMPTE specifies [S/I].
2. 100 Ω differential paths between LMH0397 and SFP (TD/RD, AC-coupled); design for 12G (LMH1297 upgrade) so loss,
   via stubs and skew stay low [S/B/I].
3. LDO and supply noise into the reclockers' PLLs: 2.5 V supply decoupled at the part [I].
4. ESD at the BNC and header [B].

## 6. Constraints
- 70 × 42 mm outline [S]; BNCs, SFP cage and USB-C on board edges [I].

## 7. Parts
- Required or named by the source: LMH0397 (×2), SFP+ connector, BNC (×2), USB-C [S].
- Used by the reference board (free to change): TPS73801 (2), AP22615A, NTS0102 (2), NTS0104, TPD4E05U06 (4), Amphenol
  031-70526-21 BNC, Bel Fuse SFP+ cage and connector, GCT USB4105 [B].

## 8. Open questions and assumptions
- Total supply current (SFP module ~1 W, LMH0397 ~0.3 W each [I]) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 70.0 × 42.0 mm, 212 footprints, 123 nets; 88 resistors, 59 capacitors, 9 LEDs [B].
