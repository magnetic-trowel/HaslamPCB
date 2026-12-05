# SDTV2CSI: analog SD video (CVBS/S-Video/YPbPr) to MIPI CSI-2 decoder board for a Raspberry Pi

Corpus id: `pcbcorpus-rniwase-sdtv2csi-sdtv2csi` · Source: https://github.com/rniwase/sdtv2csi @ `abe6b2edf319` (CC0-1.0) · Evidence: partial

## 1. Goal
A small adapter that decodes standard-definition analog video with an Analog Devices ADV7280A-M and outputs it as
MIPI CSI-2 so a Raspberry Pi camera port can capture it [S/B]. Users are hobbyists digitising or using analog cameras
and retro video sources [I]. Success: a clean, stable decoded picture (NTSC/PAL) delivered over the Pi's CSI cable [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Video in | in | up to 8 analog inputs AIN1-AIN8 (CVBS, Y/C, YPbPr) | 1 Vpp into 75 Ω, AC-coupled with divider per ADV7280A [I] | 2x8 2.54 mm header | [B] |
| CSI-2 | out | 1 data lane + clock (D0, CLK), I2C (SDA/SCL), GPIO, 3.3 V in | D-PHY ~216-432 Mb/s class [I], 100 Ω | 15-pin 1.0 mm FPC (Raspberry Pi CSI, top contact) | [B] |
| Control | in/out | INTRQ, PWRDWN, RESET, GPO | 3.3 V | via CSI GPIO / header | [B] |

## 3. Power
- 3.3 V from the Raspberry Pi through the CSI connector [B/I].
- NJM12888 LDO 3.3 V → 1.8 V, split by filters into AVDD, DVDD, PVDD (PLL) and MVDD (MIPI) 1.8 V domains [B].
- DVDDIO at 3.3 V [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Decoder | ADV7280A-M (MIPI CSI-2 output) | [S] |
| REQ-2 | Output | MIPI CSI-2 to Raspberry Pi camera connector | [S/B] |
| REQ-3 | Crystal | 28.63636 MHz | [B] |

## 5. What we care about (in priority order)
1. Analog video input fidelity: 75 Ω terminations and AC-coupling/divider networks per input, kept away from the
   crystal and MIPI lanes; AVDD filtered and AGND quiet [I].
2. Supply domain separation: PVDD (PLL) and AVDD need ferrite/RC isolation from DVDD and MVDD, each with local
   decoupling [B/I].
3. MIPI CSI-2 lanes: 100 Ω differential, matched clock to data, short to the FPC [I].
4. Crystal: 28.63636 MHz with load capacitors next to XTALP/XTALN [B/I].

## 6. Constraints
- Uses the Raspberry Pi 15-pin CSI FPC connector [B].
- 2-layer board [B].

## 7. Parts
- Required or named by the source: ADV7280A-M [S].
- Used by the reference board (free to change): NJM12888F18 LDO, ABM8G 28.63636 MHz crystal, TE 1-84953-5 FPC,
  2x8 header, 21 resistors, 30 capacitors [B].

## 8. Open questions and assumptions
- Which input formats are wired (CVBS only or Y/C, YPbPr) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 25.0 × 40.0 mm, 67 footprints, 55 nets; silk "SDTV to CSI Video Decoder" [B].
