# Winterbloom Castor & Pollux mainboard: dual Juno-style oscillator for Eurorack

Corpus id: `wntrblm-castor-and-pollux-mainboard` · Source: https://github.com/wntrblm/Castor_and_Pollux @ `652b28c950ed` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
The main circuit board of a Eurorack synthesizer module with two oscillators ("Castor" and "Pollux") modelled on the
Roland Juno's digitally-controlled oscillator [S]. A microcontroller reads pitch and pulse-width CVs and front-panel
pots, sets analog control voltages through a DAC, and times the analog ramp cores; the module outputs ramp, pulse and
sub-oscillator waveforms and a mix [S/B/I]. Users are modular-synth musicians; the module is calibrated against a
bench PSU and tuner after flashing [S]. Success: tracks 1 V/octave across the CV range after calibration, low noise
and no audible digital bleed on the audio outputs [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Castor/Pollux pitch CV | in | 1 V/oct pitch | roughly -0.5 to +6 V (calibration range) | 3.5 mm jacks | [S/B] |
| Castor/Pollux duty CV | in | pulse-width modulation | Eurorack CV, ±5 V class [A] | 3.5 mm jacks | [B] |
| Oscillator outputs x2, mix out | out | audio waveforms | Eurorack audio, ~10 Vpp [A] | 3.5 mm jacks | [B] |
| Front-panel pots, button | in | pitch, duty, LFO, mix controls | 0-3.3 V to ADC | panel pots (on board or companion board) [A] | [B] |
| USB | bidirectional | firmware update, calibration, settings | USB 2.0 full speed | micro-USB + alternate pads | [B] |
| SWD | in | debug, flashing | 3.3 V | Cortex 2x5 1.27 mm | [S/B] |
| Eurorack power | in | +12 V, -12 V, GND | tens of mA each [A] | 2x5 shrouded header | [B] |
| LEDs | out | 8 status/indicator LEDs | — | LEDs | [B] |

## 3. Power
- Eurorack ±12 V bus via a keyed 2x5 header; reverse-protection diodes [B/I].
- LD1117 3.3 V LDO for the MCU; separately filtered +3.3VA analog rail [B].
- LM4040 10 V precision shunt reference (VREF-10) for CV scaling and the DAC/ramp circuits [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Format | Eurorack module | [S] |
| REQ-2 | Function | two Juno-inspired oscillators | [S] |
| REQ-3 | Calibration | pitch CV calibrated over about -0.5 to 6.1 V | [S] |
| REQ-4 | Programming | SWD probe (e.g. Black Magic) | [S] |

## 5. What we care about (in priority order)
1. Pitch accuracy: pitch CV inputs feed op-amp scaling into the MCU ADC with an external reference; offset and noise
   translate directly into tuning error (1 mV ≈ 1.2 cents at 1 V/oct); quiet analog ground, reference and ADC paths
   away from digital clocks [I].
2. Analog waveform cores: ramp charge/reset, pulse comparators and sub-octave flip-flops (74LVC2G74) driven by MCU
   timers; fast digital edges must not couple into the ramp capacitors or outputs [B/I].
3. DAC (MCP4728, I2C) control voltages and the 10 V reference: low-noise, stable, separated from the ±12 V bulk
   currents [B/I].
4. Supply separation: ±12 V op-amp rails, 3.3 V digital and 3.3 V analog with distinct return paths [B/I].
5. USB full-speed pair with ESD (USBLC6) [B].

## 6. Constraints
- Eurorack mechanics: 3U height, panel width in HP, jacks and pots aligned to the front panel, power header keyed at
  the rear [S/I].

## 7. Parts
- Required or named by the source: none specific [S].
- Used by the reference board (free to change): ATSAMD21G18A MCU, MCP4728 quad DAC, 4x TL074, MCP6004, 2x MCP6001,
  2x 74LVC2G74, LM4040-10 reference, LD1117-3.3, USBLC6-2SC6, Thonkiconn-style jacks [B].

## 8. Open questions and assumptions
- Whether pots are on this board or on a separate panel board [A].
- Output levels and module current draw [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 70.8 × 108.0 mm, 235 footprints, 150 nets; 81 resistors, 51 capacitors, 7 diodes, 8 LEDs,
2 transistors; partially routed in the corpus [B].
