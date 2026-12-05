# High-voltage LED constant-current supply: mains-driven LED string driver with linear current regulators

Corpus id: `d3a-pcb-constant-current-ac-hv` · Source: https://github.com/PCBench/PCBench @ `dec3be75cbde` (GPL-3.0-only) · Evidence: thin

## 1. Goal
A small "high voltage LED power supply" (silk) that drives an LED string from an AC input through constant-current
regulators [B]. Upstream text describes only the routing dataset it comes from, so the purpose is inferred from
silk, parts and nets [I]. Success: a fixed LED current from a high-voltage AC source, safe spacing between the
high-voltage nets [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| AC_IN1/AC_IN2 | in | AC supply | high voltage (mains or rectified HV, value unknown) [A] | 5 × 10 mm solder-wire pads | [B] |
| POS_OUT/NEG_OUT | out | LED string | constant current, 2 × 30 mA class [I] | solder-wire pads | [B] |

## 3. Power
- Rectifier diode and a smoothing capacitor, then two NSI45030 constant-current regulators (30 mA, 45 V class
  each, confirm from datasheet) [B/I]. The regulators drop the difference between rectified input and LED string
  voltage and dissipate it [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Constant LED current | set by NSI45030 (~30 mA each) | [B/I] |

## 5. What we care about (in priority order)
1. High-voltage spacing: AC and rectified nets need creepage/clearance for the input voltage (IPC-2221/IEC 62368
   tables) [I].
2. Heat: each regulator dissipates (V_in − V_LED) × I; copper area around their tabs spreads it [I].
3. Wire pads must carry the current and suit hand soldering [I].

## 6. Constraints
- Long narrow strip board; wire pads at the ends [B/I].

## 7. Parts
- Used by the reference board (free to change): NSI45030AT1G ×2, 1 diode, 1 capacitor, 4 solder-wire pads [B].

## 8. Open questions and assumptions
- Input voltage (mains 230/120 V AC vs lower AC) and whether the regulators are in series or parallel [A].
- No isolation: touch safety of the LED string [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 81.0 × 22.0 mm, 12 footprints, 5 nets; silk "High voltage LED power supply v1.0" [B].
