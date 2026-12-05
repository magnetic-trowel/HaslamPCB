# Antmicro OV5640 dual camera board: two 5 MP sensors on MIPI CSI-2 over one FFC

Corpus id: `antmicro-ov5640-dual-camera-board-ov5640-dual-camera-board` · Source: https://github.com/antmicro/ov5640-dual-camera-board @ `055001427fad` (Apache-2.0) · Evidence: rich

## 1. Goal
A camera board carrying two OmniVision OV5640 5 MP rolling-shutter RGB sensors, for stereo or dual-view vision on
Antmicro's Jetson, Kria, Coral and Snapdragon baseboards [S]. Each sensor has its own 2-lane MIPI CSI-2 link and I2C
bus, all brought to one 50-pin FFC [S]. Success: both sensors stream full resolution reliably through the FFC with
S-mount lenses fitted [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| FFC | out | 2× MIPI CSI-2 (clock + 2 data lanes each) | up to ~800 Mbit/s per lane [I], 100 Ω diff | 50-pin FFC (WE 68715014522) | [S/B] |
| FFC | bidirectional | 2 independent I2C buses | 400 kHz | same | [S] |
| FFC | in | power (+5V and/or +3V3), reset, strobe/FREX | — | same | [B] |
| Lens holders | mech | S-mount (M12) lens over each sensor | 20 mm hole spacing | — | [S] |

## 3. Power
- Input from the FFC (+5 V/+3.3 V) [B]; TLV73328 LDO makes 2.8 V (sensor AVDD), TLV73315 makes 1.5 V (DVDD) [B];
  DOVDD at 1.8-2.8 V [I]. Ferrite/inductor filters (4 inductors) isolate per-sensor analog rails M1/M2_AVDD [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Sensors | 2× OV5640, 5 MP (2592×1944) rolling shutter | [S] |
| REQ-2 | Interface | independent 2-lane MIPI CSI-2 per sensor | [S] |
| REQ-3 | Configuration | separate I2C bus per sensor | [S] |
| REQ-4 | Connector | single 50-pin FFC | [S] |
| REQ-5 | Lens mount | S-mount holder, holes 20 mm apart | [S] |
| REQ-6 | Clock | on-board clock source for the sensors | [S] |

## 5. What we care about (in priority order)
1. Image quality: sensor AVDD clean; LDO output noise and ripple low, ferrite-isolated per sensor [I].
2. MIPI CSI-2 pairs: 100 Ω differential, data matched to clock within each link, short to the FFC with continuous
   ground [I].
3. Optics mechanics: sensor centred under its lens-holder hole pattern; spacing between the two sensors (stereo
   baseline) not stated [S/A].
4. 24 MHz clocks (XVCLK) short and away from the CSI lanes [B/I].

## 6. Constraints
- S-mount lens-holder holes spaced 20 mm around each sensor [S].
- Thin elongated board with FFC at one end [I].

## 7. Parts
- Required or named by the source: 2× OV5640, 50-pin FFC, S-mount lens holders, clock generator [S].
- Used by the reference board (free to change): TLV73328, TLV73315, 2× 24 MHz oscillators, WE 68715014522 FFC [B].

## 8. Open questions and assumptions
- Distance between sensors (stereo baseline) [A].
- Which baseboard rail feeds the camera and its current budget [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 100.0 × 25.0 mm, 92 footprints, 124 nets; 15 resistors, 50 capacitors, 4 inductors; rev 1.3.1 [B].
