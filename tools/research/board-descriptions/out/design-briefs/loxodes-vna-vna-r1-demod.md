# Loxodes VNA rev 1 demodulator: dual-channel mixer board of a microwave vector network analyzer

Corpus id: `loxodes-vna-vna-r1-demod` · Source: https://github.com/loxodes/vna @ `35c49decfc71` (MIT) · Evidence: thin

## 1. Goal
One module of a proof-of-concept two-port microwave vector network analyzer [S]. From its parts, this board takes the
forward and reverse coupler outputs (CPL_FWD, CPL_REV) and down-converts them with two LTC5548 mixers driven by a
shared local oscillator that is split, optionally frequency-doubled and amplified, producing IF outputs for a
separate digitiser [B/I]. Success: matched, low-loss, well-isolated A and B channels across the microwave range so
the ratio measurement is accurate [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| CPL FWD, CPL REV | in | RF from directional coupler | microwave, up to ~6-12 GHz [I/A], 50 Ω | SMA | [B] |
| LO in | in | local oscillator | microwave, 50 Ω | SMA | [B/I] |
| IF out A/B | out | down-converted IF | low MHz [A] | SMA / via control connector [A] | [I] |
| Control | in | enables for mixers, doublers, LO amp; power | 3.3 V logic (buffered by 74HC244) | 2x5 IDC header | [B] |

## 3. Power
- Input supplies via the IDC header (+5V, VPP) [B/A]; LD39100 and ADP7158 low-noise LDOs make +3V3 and the RF
  supplies [B]. Load: two LTC5548 mixers and two SKY65013 amplifiers, roughly 100-300 mA total [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | two matched receive channels (A, B) | [B/I] |
| REQ-2 | Mixers | LTC5548 (2-14 GHz class with integrated LO doubler [I]) | [B] |
| REQ-3 | Control | digital enables per stage | [B] |

## 5. What we care about (in priority order)
1. Microwave signal paths: 50 Ω controlled-impedance lines (grounded coplanar) from SMAs to mixers and from the LO
   splitter to each mixer, with ground via fences; channel A and B paths symmetric so their phase tracks [I].
2. Channel isolation: leakage between A and B and from LO into RF ports limits dynamic range [I].
3. Supply noise: LDO outputs to mixers and amplifiers well decoupled at RF; digital control lines kept off the RF [I].
4. Attenuator pads (PAT0510S) set levels and improve match; place in-line on the RF path [B/I].

## 6. Constraints
- Board is a module in a larger multi-board VNA system; connector interfaces fixed by the other modules [I].

## 7. Parts
- Used by the reference board (free to change): LTC5548 (2), SKY65013-70LF amplifiers (2), power splitter, PAT0510S
  attenuators (2), resistive bridges (2), HMC657LP2E (2 × 2 mm DFN-6 RF part, role to confirm [A]), ADP7158, LD39100, 74HC244, SMA
  connectors (5), 2x5 IDC header [B].

## 8. Open questions and assumptions
- Frequency range and IF frequency [A]; role of the resistive bridges (likely reflectometer bridges) [A].
- The project is marked as under development; reproduction not recommended [S].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 78.5 × 55.5 mm, 588 footprints (many are likely via-fence or shield items), 77 nets; silk
"vna demod 2018.05" [B].
