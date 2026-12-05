# LumenPnP motherboard: motion and I/O controller for an open-source pick-and-place machine

Corpus id: `opulo-inc-lumenpnp-mobo` · Source: https://github.com/opulo-inc/lumenpnp @ `64cf68d5b798` (CERN-OHL-W-2.0) · Evidence: partial

## 1. Goal
The main controller of the LumenPnP, an open-source desktop pick-and-place machine used in daily production to assemble
circuit boards [S]. It drives the stepper motors of the gantry and nozzles, reads limit switches and vacuum pressure
sensors, switches pumps, valves and lights, and talks to the host PC over USB and to powered feeders over RS-485 [B/I].
Success: smooth, quiet, accurate motion, reliable vacuum sensing for part pick detection, and robust feeder bus [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| DC input | in | machine power (VIN/VDC) | 24 V class (confirm), several amps | barrel jack | [B/A] |
| USB | bidirectional | host (OpenPnP) commands | USB 2.0 full speed, 90 Ω | USB-B | [B/I] |
| Stepper motors (6) | out | bipolar steppers A1/A2/B1/B2 | up to ~2 A RMS per TMC2226 (confirm setting) | 6 × JST PH 4-pin | [B/I] |
| Limit switches | in | X/Y and Z limits | 3.3-5 V logic | JST PH 4/5-pin | [B] |
| MOSFET outputs (4) | out | pumps, solenoid valves (MOS1-4) | VIN level, ~1 A class | 4 × JST PH 2-pin | [B/I] |
| Fan | out | fan | VIN level | JST PH 2-pin | [B] |
| Lights | out | top and bottom camera ring lights | PWM | JST PH 3-pin | [B] |
| Feeder bus | bidirectional | RS-485 to powered feeders | half-duplex, ~115 kbit/s-1 Mbit/s, 120 Ω | in HOST/power connector | [B/I] |
| Pressure sensors | in | 2 vacuum sensors (XGZP6857D) via I2C mux | I2C | on board, with tubing ports | [B] |
| Debug | bidirectional | SWD | 3.3 V | 2×5 1.27 mm | [B] |
| Buttons | in | reset, boot | — | 2 | [B] |

## 3. Power
- Input from a DC jack (VIN) [B]; voltage not stated, 24 V typical for this machine class [A].
- TPS54560B buck (4.5-60 V in, 5 A, ~100 kHz-2.5 MHz adjustable; confirm) to +5 V; +3.3 V from small regulators [B/I].
- Stepper drivers powered directly from VIN [I].
- Reverse-polarity protection with P-MOSFETs (FDS4435) [B/I]; TVS/ESD on USB, RS-485 and external I/O (PESD, SRV05) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | controller for LumenPnP pick-and-place machine | [S] |
| REQ-2 | Stepper axes | 6 drivers (TMC2226, UART-configured) | [B] |
| REQ-3 | Vacuum sensing | 2 pressure sensors | [B] |
| REQ-4 | Feeder bus | RS-485 | [B] |
| REQ-5 | Host link | USB | [B] |

## 5. What we care about (in priority order)
1. Stepper driver power: six TMC2226 at up to ~2 A each from VIN; motor-current loops, sense resistors, and the
   driver's exposed pad must sink heat into copper [I].
2. Buck converter (TPS54560B): tens of volts in, 5 V out, switching noise kept away from analog pressure sensors and
   USB [I].
3. Inductive loads on MOSFET outputs (pumps, valves): flyback diodes and return paths [I].
4. RS-485 feeder bus with ESD and termination; long cables through the machine [I].
5. Pressure sensors: analog/low-noise I2C sensors with pneumatic ports; mechanical access for tubing [B/I].
6. USB full-speed pair (90 Ω) with ESD [I].

## 6. Constraints
- Mounts in the LumenPnP frame; connector positions face cable runs (not stated here) [A].
- All motor and I/O connectors JST PH [B].

## 7. Parts
- Required or named by the source: none in the provided text [S].
- Used by the reference board (free to change): STM32F407VE MCU, 8 MHz crystal, 6 × TMC2226, TPS54560B buck,
  MAX3078E RS-485 transceiver, PCA9545A I2C mux, 2 × XGZP6857D pressure sensors, 2 × FDS4435BZ, ESD parts [B].

## 8. Open questions and assumptions
- Input voltage and total current [A].
- Motor current per axis [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 149.0 × 95.0 mm, 399 footprints, 262 nets; 70 resistors, 124 capacitors, 26 inductors, 12 diodes,
3 LEDs, 6 transistors [B].
