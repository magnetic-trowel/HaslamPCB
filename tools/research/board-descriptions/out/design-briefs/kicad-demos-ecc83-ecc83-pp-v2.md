# KiCad demo ECC83 push-pull: single-tube (12AX7) through-hole audio preamplifier

Corpus id: `kicad-demos-ecc83-ecc83-pp-v2` · Source: https://gitlab.com/kicad/code/kicad.git @ `69cafb907ebc` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
A small through-hole vacuum-tube audio preamplifier stage around one ECC83 (12AX7) dual triode, from KiCad's demo
projects [S/B]. Success: amplifies a line-level audio input with low hum, safe high-voltage spacing [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| IN | in | audio | line level, 20 Hz-20 kHz [I] | 2-pin header | [B] |
| OUT | out | audio | ~1 V class [I] | 2-pin header (output through coupling cap) | [B] |
| POWER | in | anode (B+) supply | ~150-300 V DC, a few mA [A] | 2-pin header | [B] |
| Heater | in | 6.3 V or 12.6 V heater | ~150-300 mA [I] | 2-pin header (CONN_2) [A] | [B/I] |

## 3. Power
External high-voltage B+ for the anodes and a separate heater supply [I]. No on-board supply [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Tube | ECC83 / 12AX7 | [B] |
| REQ-2 | Technology | through-hole | [S] |

## 5. What we care about (in priority order)
1. High voltage: B+ (hundreds of volts) to anodes; clearance and creepage from low-voltage and grounded nets [I].
2. Hum and noise: grid input is high impedance; keep it away from heater wiring and B+ ripple; star ground [I].
3. Tube heat: the valve runs warm; keep electrolytic/film caps off it [I].

## 6. Constraints
- Tube socket (9-pin noval) footprint and through-hole parts [S/B].

## 7. Parts
- Used by the reference board (free to change): ECC83, 4 resistors, 2 capacitors, four 2-pin headers [B].

## 8. Open questions and assumptions
- B+ voltage and heater wiring [A]. "pp" suggests push-pull; with one dual triode this is likely a cathode-follower
  or SRPP-style stage [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 48.26 × 41.91 mm, 15 footprints, 13 nets [B].
