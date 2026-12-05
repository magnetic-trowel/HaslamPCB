# Antmicro OV9281 dual camera board: stereo pair of 1 MP global-shutter sensors on two MIPI CSI-2 links

Corpus id: `antmicro-ov9281-camera-board-ov9281-dual-camera-board` · Source: https://github.com/antmicro/ov9281-camera-board @ `ea69666fa06f` (Apache-2.0) · Evidence: rich

## 1. Goal
A dual camera module with two OmniVision OV9281 monochrome global-shutter sensors, for stereo vision or dual-camera
machine-vision work on an embedded host [S/I]. Each sensor has its own 2-lane MIPI CSI-2 link to the host over a
flat cable and takes a standard M12 (S-mount) lens holder [S]. Success: both sensors stream 1280 × 800 at 60 fps
reliably and can be synchronised [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host FFC | bidirectional | 2× MIPI CSI-2 (CLK + 2 data lanes each), 2× I2C (SCCB), resets, VSYNC, 3.3 V power | CSI-2 D-PHY up to ~800 Mb/s/lane [I], 100 Ω differential; I2C 3.3 V | 50-pin double-sided FFC (WE 687150) | [S/B] |
| Optics | in | M12 lens holders | — | mounting holes per sensor | [S] |

## 3. Power
3.3 V from the host; three LDOs (TLV733) make 2.8 V (AVDD), 1.8 V (DOVDD) and 1.2 V (DVDD) shared by the sensors,
with ferrite-bead filtering into each sensor's supplies (M1_/M2_ AVDD, DOVDD, DVDD, PVDD) [B/I]. Total ~150-250 mA [A].
NTB0104/NTS0104 level shifters translate I2C, reset and VSYNC between 3.3 V host and 1.8 V sensors [B]. Each sensor
has a 24 MHz oscillator for MCLK [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensors | 2× OV9281, 1280 × 800, 3 µm pixels, 1/4", 60 fps, 8/10-bit RAW | [S] |
| REQ-2 | Host link | separate 2-lane MIPI CSI-2 per sensor | [S] |
| REQ-3 | Optics | mounting holes for M12 lens holders | [S] |

## 5. What we care about (in priority order)
1. MIPI CSI-2 lanes: six 100 Ω differential pairs (clock + 2 data per camera) from sensor to FFC; tight intra-pair
   and lane-to-clock skew, continuous ground reference, no stubs [S/I].
2. Optical mechanics: sensor centres fixed by lens-holder mounting holes; the stereo baseline is a mechanical
   requirement [S/I].
3. Sensor analog supply (AVDD 2.8 V) quiet: noise appears as fixed-pattern or row noise; LDOs and filters per
   sensor [I].
4. MCLK 24 MHz oscillators: short, away from CSI lanes [B/I].
5. Bottom-side sensor clearances (sensors with lens holders on one side, connector and parts on the other) [I].

## 6. Constraints
- Long narrow board carrying two lens holders; FFC to the host [B/I].
- M12 lens holder mounting holes around each sensor [S].

## 7. Parts
- Required or named by the source: 2× OV9281 [S].
- Used by the reference board (free to change): TLV73328/18/12 LDOs, NTB0104 and NTS0104 level shifters, 2× 24 MHz
  oscillators, WE 68715014522 FFC connector [B].

## 8. Open questions and assumptions
- Stereo baseline distance [A]. Hardware sync between sensors (VSYNC nets suggest frame sync) [B/A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 100.0 × 25.0 mm, 82 footprints, 124 nets; 18 resistors, 36 capacitors, 6 inductors (ferrites);
silk "OV9281 Dual Camera Board Rev.1.1.2 11/2023" [B].
