# Olimex DCDC-50-5-12: industrial 8-50 V input buck module, 5 V or 12 V at 1.5 A

Corpus id: `olimex-dcdc-50-5-12-dcdc-50-5-12-rev-a1` · Source: https://github.com/OLIMEX/DCDC-50-5-12 @ `3c03dc40c82e` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A power-supply module that powers OLinuXino single-board computers from industrial 24 V or 12/24 V vehicle
batteries [S]. It steps 8-50 V down to 5 V or 12 V at up to 1.5 A over the -40 to +85 °C range [S]. Success: stable
output across input range and temperature, survives automotive input conditions [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input (IN1, IN2) | in | supply | 8-50 V DC | two input connectors (terminal and jack) [B/I] | [S/B] |
| DC output (OUT1, OUT2) | out | regulated output | 5 V or 12 V (assembly option), 1.5 A | two output connectors | [S/B] |

## 3. Power
- Non-synchronous buck (TX4138, ~60 V class, ~250 kHz f_sw, confirm from datasheet) with external catch diode,
  inductor, feedback divider setting 5 or 12 V, current limit resistor (ILIM) [B/I].
- Input protection: series/reverse-polarity diode and TVS likely among the 3 diodes [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Input voltage | 8-50 V DC | [S] |
| REQ-2 | Output | 5 V/1.5 A or 12 V/1.5 A | [S] |
| REQ-3 | Temperature | -40 to +85 °C | [S] |
| REQ-4 | Size | 50 × 35 × 15 mm | [S] |

## 5. What we care about (in priority order)
1. Buck hot loop: input capacitor, high-side switch (in IC) and catch diode form the pulsed-current loop at up to
   50 V; the SW node swings 0-50 V at f_sw and is the main EMI source [B/I].
2. Heat: catch diode carries ~1 A average at low duty (5 V out from 50 V in) and the IC dissipates ~1 W; exposed pad
   (ESOIC-8) needs copper heat spreading [I].
3. Feedback node Vfb: high-impedance, kept away from SW [I].
4. Input/output current paths sized for 1.5 A out and ~1 A in [I].
5. Spacing for 50 V nets (low, but on automotive transients up to ~60 V) [I].

## 6. Constraints
- Module size 50 × 35 mm, 15 mm tall [S].
- Industrial temperature range parts [S].

## 7. Parts
- Used by the reference board (free to change): TX4138 buck controller/switch, 1 inductor, 3 diodes, 7 capacitors,
  9 resistors [B].

## 8. Open questions and assumptions
- Switching frequency and inductor value [A]. Load-dump or reverse-battery protection level [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 50.8 × 35.56 mm, 46 footprints, 21 nets; silk "8-50VDC_IN1/IN2", "5/12VDC_OUT1/OUT2", Rev.A [B].
