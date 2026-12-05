# Loxodes VNA rev1 synthesizer: microwave LO/RF source module for an open-hardware vector network analyzer

Corpus id: `loxodes-vna-vna-r1-synth` · Source: https://github.com/loxodes/vna @ `35c49decfc71` (MIT) · Evidence: partial

## 1. Goal
One module of a two-port microwave vector network analyzer under development [S]. This board generates the
stimulus and local-oscillator signals with a wideband PLL synthesizer (LMX2594, up to ~15 GHz), amplifies them and
switches the RF output between the two VNA ports [B/I]. Success: clean, low-spur, level-controlled microwave signal
at the selected port, controlled over SPI from the main board [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Synth reference | in | SYNTH_REF_P/N | differential reference clock (tens-hundreds MHz) [I] | SMA | [B] |
| RF port outputs | out | PORT_1, PORT_2 (via ADRF5020 SPDT) | microwave, 50 Ω, up to ~15-20 GHz [I] | SMA | [B] |
| LO outputs | out | LO_PORT1, LO_PORT2, AUX_OUT | microwave, 50 Ω | SMA | [B] |
| Control | in | SPI (SCK, SDI), LMX_CS/CE, DAC_CS, PORT_SEL, ~AMP_EN; lock detect out | 3.3 V logic, buffered (74HC244) | 2x10 IDC header | [B] |
| Power | in | supplies | +5 V and others via header [I] | IDC header | [B/I] |

## 3. Power
- Rails: +5V input, +3V3 (LD39100 class LDO), +2V5 and -2V5 (LM27762 inverting charge pump + LDO pair), low-noise
  LDO (ADP7158) for the synthesizer, amplifier drain AMP_VD set by a DAC (LTC2630) and op-amp (LTC2054) [B/I].
- Amplifier MAAM-011100 gain/drain control through AMP_VCTL [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Synthesizer | wideband PLL (LMX2594 class) | [B] |
| REQ-2 | Port switching | SPDT microwave switch between 2 ports | [B] |
| REQ-3 | Control | SPI from host header | [B] |

## 5. What we care about (in priority order)
1. Microwave lines: 50 Ω grounded coplanar waveguide on a thin RF dielectric, dense via fencing, minimal
   discontinuities from LMX2594 outputs through amplifier and switch to edge SMAs; port-to-port isolation [I].
2. Synthesizer phase noise: VCO and charge-pump (CPOUT) loop filter kept compact and away from digital SPI and the
   charge pump converter; ultra-low-noise LDO supply [B/I].
3. Supply noise: LM27762 charge pump switches (~0.5-2 MHz, confirm) and is an aggressor for the synth and amp [I].
4. Reference input: differential pair, 100 Ω [I].
5. Heat: amplifier and LDOs dissipate ~1 W total; thermal vias under the amplifier paddle [I].

## 6. Constraints
- SMA connectors on board edges; IDC header to the VNA motherboard [B/I].
- RF laminate or controlled stackup with thin top dielectric [I].

## 7. Parts
- Used by the reference board (free to change): TI LMX2594, ADI ADRF5020 switch, MACOM MAAM-011100 amplifier, ADP7158
  and LD39100 LDOs, LM27762 ±charge pump, LTC2630 DAC, LTC2054 op-amp, 74HC244 buffer, 74LVC1G32, 7 SMA [B].

## 8. Open questions and assumptions
- Board is still under development upstream; frequency range and output power are inferred from parts [A].
- Silk reads "vna demod" though the file is the synthesizer board [B]; module role confirmed only by parts [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 78.0 × 56.0 mm, 485 footprints (many via-fence or stitching items likely), 92 nets; 50 resistors,
62 capacitors, 3 inductors, 2 LEDs; silk "vna demod 2018.05" [B].
