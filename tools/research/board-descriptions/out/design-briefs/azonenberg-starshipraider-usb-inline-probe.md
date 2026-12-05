# USB 2.0 inline probe: pass-through fixture that taps a USB 2.0 data pair to two SMA connectors

Corpus id: `azonenberg-starshipraider-usb-inline-probe` · Source: https://github.com/azonenberg/starshipraider @ `93b2d0d19ce3` (BSD-3-Clause) · Evidence: thin

## 1. Goal
A small test fixture placed inline in a USB 2.0 cable: a host plugs into one side, a device into the other, and the
D+/D- lines are tapped to two SMA outputs so an oscilloscope or protocol analyser can observe the traffic [B/I]. It
belongs to the author's test-and-measurement project family (PHY fixtures) [S]. Success: the USB link still works at
high speed (480 Mb/s) with the probe inserted, and the scope sees a faithful copy of the signal [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-A | bidirectional | to device | USB 2.0, D+/D- 90 Ω diff, VBUS 5 V | USB-A receptacle | [B] |
| USB-B | bidirectional | to host | same | USB-B receptacle (THT) | [B] |
| PROBE_P / PROBE_N | out | tapped D+ / D- | attenuated copy of D+/D- into 50 Ω scope inputs [I] | 2× edge-launch SMA | [B] |

## 3. Power
None of its own: VBUS and shield pass straight through from host to device [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Pass USB 2.0 through without breaking the link | up to 480 Mb/s | [I] |
| REQ-2 | Tap each data line to an SMA | resistive tap (2 resistors) with series caps [B/I] | [B] |

## 5. What we care about (in priority order)
1. Through-path impedance: D+/D- is a 90 Ω differential pair; the tap stubs must be as short as possible so the
   through path stays close to 90 Ω at HS edge rates (~500 ps) [I].
2. Tap fidelity: each tap is a high-value series resistor (and capacitor) into a 50 Ω SMA, forming a divider probe;
   the trace after the resistor is 50 Ω single-ended to the SMA [I]. Confirm resistor values [A].
3. Ground and shield continuity between the two USB connectors and the SMA grounds [I].

## 6. Constraints
- SMA connectors are edge-launch, so they sit on a board edge [B].
- Small fixture board, no enclosure stated [I].

## 7. Parts
- Required or named by the source: none beyond the project name [S].
- Used by the reference board (free to change): Samtec edge-mount SMA ×2, Amphenol UE27AC54100 USB-A, CUI UJ2-BH-1
  USB-B, 2 resistors, 2 capacitors [B].

## 8. Open questions and assumptions
- Tap resistor values and resulting attenuation (e.g. 450 Ω for 10:1 into 50 Ω) [A].
- Whether the probe must support only full speed or also high speed [A].
- Upstream text describes the umbrella project only; purpose inferred from parts, nets and silkscreen [I].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 59.5 × 30.0 mm, 12 footprints, 9 nets (D_P, D_N, PROBE_P, PROBE_N, VBUS, SHLD, GND); silk
"USB 2.0 Inline Probe", "v0.1 2019-04-23" [B].
