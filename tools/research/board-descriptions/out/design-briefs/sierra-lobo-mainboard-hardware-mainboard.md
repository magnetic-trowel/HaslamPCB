# Sierra Lobo mainboard rev C: PyCubed-derived CubeSat flight computer, power system and radio board

Corpus id: `sierra-lobo-mainboard-hardware-mainboard` · Source: https://github.com/Sierra-Lobo/mainboard-hardware @ `c808db8ca412` (CC-BY-SA-4.0) · Evidence: partial

## 1. Goal
The main avionics board of a CubeSat (Foras Promineo), adapted from the open PyCubed mainboard [S]. It combines the
flight microcontroller, two IMUs, two LoRa radios, GPS, non-volatile memory, solar battery charging, switched 5 V
rails for payload and attitude control, deployment burn-wire control and launch inhibits, and plugs into a
backplane through a card-edge connector instead of cables [S/B]. Success: survives launch and orbit, safe inhibits
until deployment, reliable power and radio links [I]. Upstream marks the design as in progress [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Backplane edge | bidirectional | battery, solar panel inputs (+Y, -Z with thermistor lines), buses (I2C, SPI, UARTs), GPIO/PWM for attitude drivers, analog inputs | battery ~7-8 V [A]; logic 3.3 V | card edge for Samtec HSEC8-160 | [S/B] |
| Radio 1, Radio 2 | bidirectional RF | LoRa links via RFM98PW | 433 MHz class [A], up to +20 dBm, 50 Ω | SMPM coax | [B/I] |
| GPS antenna | in RF | GNSS with antenna bias (GPS_PWR) | 1575 MHz, 50 Ω | SMPM coax | [B] |
| USB | bidirectional | ground programming, charging from USB with inhibit | USB 2.0 FS | Micro-USB | [B] |
| Debug | bidirectional | SWD | 3.3 V | 2×5 1.27 mm | [B] |
| Inhibits | in | remove-before-flight and deployment switches (electronic) | — | headers/switches | [S/B] |

## 3. Power
- Battery (+BATT/-BATT) charged from solar panels by two LT3652HV solar battery chargers (input up to 34 V, ~2 A,
  MPPT-style input regulation) with NTC conditioning [S/B].
- Two TPS630701 buck-boost converters: 5 V 2 A system rail (radios) and duplicated 5 V 2 A payload/ADCS rail, each
  with enable, latch and power-good [S/B].
- 3.3 V regulator for the MCU and sensors (3V3_EN/PG) [B]; AP2161 USB power switch [B].
- Telemetry: five INA230 power monitors, two INA300 over-current comparators/latches, ATL431 references, MCP9700
  temperature sensors, NTC inputs through analog multiplexers [B].
- Burn-wire relay for antenna/panel deployment (VBURN, ENAB_BURN) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | No off-board cables; card-edge backplane interface | HSEC8-160 | [S] |
| REQ-2 | Inhibits | electronic switches replace mechanical inhibits | [S] |
| REQ-3 | IMU | two IMUs built from three discrete ICs each | [S] |
| REQ-4 | 5 V rails | buck(-boost) 5 V 2 A, duplicated for payload/ADCS | [S] |
| REQ-5 | Solar charging | higher-power charge regulator (two channels) | [S] |
| REQ-6 | MCU | 100-pin part of the PyCubed family (SAMD51 class), extra SERCOM UARTs | [S/I] |
| REQ-7 | RF traces | widths for SH260 polyimide stackup, 2 oz/1 oz copper | [S] |

## 5. What we care about (in priority order)
1. RF: two LoRa radios and GPS to SMPM connectors; 50 Ω lines on the stated polyimide stackup, radios isolated from
   each other and from the buck-boost converters [S/I].
2. Power conversion: two 5 V 2 A buck-boosts (~2.4 MHz class, confirm from datasheet) and two solar chargers
   switching up to ~1 MHz; hot loops, inductor fields near RF and IMUs [I].
3. Measurement accuracy: current-sense shunts for INA230/INA300 as Kelvin connections; analog mux, temperature and
   NTC lines are slow but low-level [B/I].
4. IMU: magnetometer-sensitive parts away from inductors and high-current loops [I].
5. Thermal/vacuum: no convection in orbit; heat leaves through copper and the card edge [I].
6. Reliability: flight-grade assembly, inhibit circuits that fail safe [I].

## 6. Constraints
- Board outline set by the backplane card-edge form; no off-board connectors except listed [S].
- Polyimide (SH260) board, 2 oz/1 oz copper, PCBWay stackup [S].
- Upstream: "design in progress, do not fab" [S].

## 7. Parts
- Required or named by the source: PyCubed architecture, HSEC8-160 edge connector [S].
- Used by the reference board (free to change): RFM98PW ×2, LT3652HV ×2, TPS630701 ×2, INA230 ×5, INA300 ×2, MR25H40
  MRAM, MAX708 supervisor, SN74LVCH245 ×2, MCP9700 ×4, ATL431 ×2, AP2161, PE014006 relay, SMPM ×3, ZX62 micro-USB [B].

## 8. Open questions and assumptions
- Exact MCU part, battery configuration and radio band [A].

## 9. Reference board (withhold for a description-only test)
8 copper layers, 90.17 × 101.14 mm, 644 footprints, 596 nets; 302 resistors, 135 capacitors, 70 transistors; title
"mainboard" rev C, Sierra Lobo [B].
