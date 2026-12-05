# DC-01 desktop companion carrier: XIAO ESP32-S3 carrier wiring battery power, display, audio and a button

Corpus id: `pcbcorpus-jangtrinh-design-os-3d-blender-desktop-companion` · Source: https://github.com/jangtrinh/design-os-3d-blender @ `0fa32f46f261` (MIT) · Evidence: partial

## 1. Goal
The electronics carrier for the DC-01 battery-powered desktop companion gadget, designed as a worked example of an
AI-agent CAD workflow [S]. It carries a purchased ESP32-S3 module (Seeed XIAO ESP32S3) and connects off-board
modules: a Li-ion charger/power-path board (BQ24074), a 5 V regulator (Pololu S7V8F5), an SPI display, optional I2S
audio, a power switch, a button and a pack thermistor [S/B]. Physical manufacture and battery operation have not been
tested; rails, transients, closed-case temperature and RF are open questions upstream [S]. Success: the module, display
and audio run from the battery pack through the external power modules [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Charger output (BQ24074_OUT) | in | SYS_RAW system supply from the charger | 1 cell Li-ion, 3.5-4.4 V [I] | J1 header | [B] |
| Power switch | both | SYS_RAW to SYS_SW | battery current, ~1 A [A] | J4 | [B] |
| 5 V regulator (S7V8F5) | both | SYS_FUSED in, COMPUTE_5V out | 5 V, ~1 A [I] | J5 wired module | [B] |
| Display | out | SPI LCD (MOSI, SCK, CS, DC, RST) and backlight LCD_BL | 3.3 V | J2 | [B] |
| I2S audio option | out | BCLK, LRCLK, DIN to an amplifier | 3.3 V | J3 | [B] |
| Button | in | momentary user button | 3.3 V | J6 | [B] |
| Charger programming / NTC | both | ISET, NTC_TS to the charger | analog | J7, J8 (10 kΩ 103AT-2 pack sensor) | [B] |

## 3. Power
- Battery pack via the BQ24074 charger board (SYS_RAW), power switch, a lead fuse (SYS_FUSED) and an S7V8F5 5 V
  buck-boost module to COMPUTE_5V for the XIAO; the XIAO's LDO makes +3V3 [S/B/I].
- Charge current set by ISET resistor, charge temperature by the pack NTC [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Compute | purchased ESP32-S3 module (XIAO ESP32S3) | [S/B] |
| REQ-2 | Power | battery with charger, fuse, switch and 5 V regulator modules | [S/B] |
| REQ-3 | Peripherals | SPI display, optional I2S audio, button | [B] |

## 5. What we care about (in priority order)
1. Battery power path current (switch, fuse, regulator) with copper sized for ~1-2 A peaks [A/I].
2. ESP32-S3 module antenna clear of copper and of the enclosure's metal parts [I].
3. SPI display lines short enough for tens of MHz [I].

## 6. Constraints
- Fits the printed DC-01 enclosure; harness endpoints still proposals upstream [S].

## 7. Parts
- Required or named by the source: purchased ESP32-S3 module [S].
- Used by the reference board (free to change): Seeed XIAO ESP32S3, connectors to BQ24074 board, Pololu S7V8F5,
  display, I2S amplifier; 4 resistors, 5 capacitors, 1 diode [B].

## 8. Open questions and assumptions
- Battery chemistry, capacity, and undervoltage behaviour are open upstream [S].
- Display type (connector name "5206") [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 54.0 × 46.0 mm, 24 footprints, 20 nets [B].
