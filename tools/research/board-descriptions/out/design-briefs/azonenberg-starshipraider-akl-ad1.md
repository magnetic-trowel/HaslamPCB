# AKL-AD1: differential active probe front end with a programmable-gain amplifier

Corpus id: `azonenberg-starshipraider-akl-ad1` · Source: https://github.com/azonenberg/starshipraider @ `93b2d0d19ce3` (BSD-3-Clause) · Evidence: thin

## 1. Goal
A small test-and-measurement probe board from an open instrument project [S]: from the parts and nets it is a
differential probe/amplifier that takes a differential input, amplifies it in a digitally controlled
variable-gain amplifier and drives a 50 Ω output to an oscilloscope [I]. A small MCU sets gain over SPI and talks
UART to a host [B/I]. Success: wide bandwidth (LMH6401 class, ~GHz) with low noise and a clean 50 Ω output [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Differential input IN_P/IN_N | in | probe signal | wideband, up to ~GHz [I] | dual SMPM | [B] |
| Output VOUT | out | amplified signal into 50 Ω | single-ended or diff [A] | edge SMA | [B] |
| ±7 V supply | in | analog power | +7 V and -7 V | two barrel jacks | [B] |
| UART | bidirectional | control/telemetry, level-shifted to VCCIO_UART | 1.8-5 V [I] | 1x4 header | [B] |
| SWD | in | MCU programming | 3.3 V | 1x5 header | [B] |

## 3. Power
- Inputs +7 V and -7 V (silk "+7VDC", "-7VDC") [B].
- Rails: 2V5_P and 2V5_N analog rails from ultra-low-noise LDOs (LT3042 positive, LT3093 negative) for the amplifier [B/I];
  2V5_D digital rail from MCP1703 for the MCU [B].
- Load: LMH6401 ~70 mA from ±2.5 V class, MCU a few mA [I] (confirm from datasheets).

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Programmable gain on the signal path | LMH6401 DVGA (SPI controlled) [B] | [I] |
| REQ-2 | Low-noise split analog supplies | ±2.5 V from ±7 V | [B/I] |
| REQ-3 | Host control | UART with level translation (TXB0104) | [B] |

## 5. What we care about (in priority order)
1. Wideband analog path: SMPM input → LMH6401 → SMA output; 50 Ω/100 Ω controlled impedance, short symmetric
   differential input, minimal stubs and pad capacitance; ~GHz bandwidth [B/I].
2. Supply noise: LT3042/LT3093 outputs feed the amplifier; their output and SET capacitors and the amplifier's
   decoupling define PSRR at high frequency [I].
3. Digital isolation: SPI to the amplifier (SCK/SDIO/CS) and MCU clocks must not couple into the analog path; VOCM
   (output common-mode) is a quiet reference [B/I].
4. Ground return continuity under RF lines on a solid inner plane [I].

## 6. Constraints
- Edge-launch SMA output; part of a test-equipment family [B/S].

## 7. Parts
- Used by the reference board (free to change): LMH6401, LT3042, LT3093, MCP1703T-2502E, TXB0104, STM32F031 (QFN28),
  Amphenol SMPM dual, Amphenol 901-10511-3 edge SMA, CUI PJ-058BH barrel jacks [B].

## 8. Open questions and assumptions
- Upstream text describes the umbrella instrument project, not this probe; purpose inferred [A].
- Required bandwidth, gain range, input attenuation and input impedance not stated [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 43.0 × 45.75 mm, 41 footprints, 28 nets; 5 resistors, 19 capacitors, 2 inductors; silk
"AKL-AD1 v0.2 A. Zonenberg 2021-01-24" [B].
