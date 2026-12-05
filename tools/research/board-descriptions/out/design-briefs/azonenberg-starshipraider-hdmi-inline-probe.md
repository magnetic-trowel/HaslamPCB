# STARSHIPRAIDER HDMI inline probe: HDMI pass-through fixture that taps the TMDS lanes to SMA ports

Corpus id: `azonenberg-starshipraider-hdmi-inline-probe` · Source: https://github.com/azonenberg/starshipraider @ `93b2d0d19ce3` (BSD-3-Clause) · Evidence: thin

## 1. Goal
A test fixture placed in line between an HDMI source and sink so the four TMDS differential pairs (and the HEC pair)
can be observed on an oscilloscope or protocol analyser through SMA connectors while the link keeps working [B/I].
It belongs to a family of test-and-measurement fixtures in the author's umbrella repository [S]. Success: the
pass-through link still trains, and the probe outputs give a faithful, low-loading copy of each lane [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| HDMI input | in | from source: TMDS_CLK, TMDS_D0-D2, HEC, CEC, DDC I2C, 5 V | TMDS ~0.25-3.4 Gbit/s per lane [I], 100 Ω differential | HDMI type A | [B] |
| HDMI output | out | to sink, same signals | same | HDMI type A | [B] |
| Probe SMAs | out | PROBE_CLK, PROBE_D0-D2, HEC probe pairs | attenuated copy of each lane [I], 50 Ω per leg | 12 edge-launch SMA | [B] |
| Headers | bidirectional | DDC SCL/SDA, CEC, 5 V access; PROBE/PASSTHRU selection jumpers | — | 1×3 and 1×2 pin headers | [B] |

## 3. Power
- No active parts; the 5 V DDC supply passes from input to output (5V_IN, 5V_OUT) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Pass HDMI through unchanged | all TMDS, HEC, CEC, DDC, 5 V | [B/I] |
| REQ-2 | Tap each TMDS lane to SMA | 4 pairs (8 SMA) | [B] |
| REQ-3 | Tap HEC pair, selectable probe or pass-through | jumpers | [B] |

## 5. What we care about (in priority order)
1. Controlled impedance of all TMDS pairs: 100 Ω differential through the board with minimal stubs; the resistive
   tap must not load the line or create reflections [I].
2. Probe path: resistor divider/pick-off feeding 50 Ω SMA legs; matched lengths within each pair and between P/N
   SMAs so the skew at the scope is small [I].
3. SMA edge launch transitions and ground return (stitching vias) [I].

## 6. Constraints
- Two HDMI receptacles and edge-launch SMAs on board edges [B].

## 7. Parts
- Used by the reference board (free to change): Samtec HDMR-19 HDMI receptacles ×2, Samtec edge SMA ×12, 48 resistors,
  24 capacitors [B].

## 8. Open questions and assumptions
- Tap topology and attenuation ratio [A]. Target HDMI version (1.4 vs 2.0 rates) [A].
- The upstream text describes the umbrella project only; purpose comes from the board title and net names.

## 9. Reference board (withhold for a description-only test)
4 copper layers, 119.5 × 52.25 mm, 110 footprints, 81 nets; silk "HDMI Inline Probe v0.1 A. Zonenberg 2019-11-24",
"PROBE", "PASSTHRU" [B].
