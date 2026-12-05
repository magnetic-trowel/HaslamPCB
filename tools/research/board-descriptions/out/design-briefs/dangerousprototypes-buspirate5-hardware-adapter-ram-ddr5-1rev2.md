# Bus Pirate 5 DDR5 RAM adapter: socket for reading a DDR5 module's SPD hub over I2C

Corpus id: `dangerousprototypes-buspirate5-hardware-adapter-ram-ddr5-1rev2` · Source: https://github.com/DangerousPrototypes/BusPirate5-hardware @ `acb9cd667ce6` (MIT) · Evidence: thin

## 1. Goal
An accessory for the Bus Pirate 5 universal serial-interface tool [S]. From its parts and nets it holds a DDR5
DIMM in a slot, powers the module's management bus and lets the Bus Pirate read or program the SPD hub over I2C
[B/I]. Success: the DIMM's SPD/sideband bus is reachable at safe voltages, with a power-good indicator [B/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Bus Pirate header | bidirectional | power (BULK_VIN), SDA, SCL, PWR_GOOD_OUT | Bus Pirate I/O 1.2-5 V; I2C ≤ 1 MHz | 1x10 2.54 mm header/socket | [S/B] |
| DDR5 module | bidirectional | SPD hub sideband HSDA/HSCL, BULK_VIN (5 V), PWR_GOOD | I2C/I3C at 3.3 V-side, module PMIC input 5 V [I] | 288-pin DDR5 DIMM socket | [B] |
| PGOOD LED | out | error indicator: off = OK, on = error | — | LED | [B] |

## 3. Power
5 V BULK_VIN passed to the DIMM PMIC; 3.3 V LDO (ME6206) for local logic and SPD I/O [B/I]. The module's PMIC
reports power good (5 V = OK) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host | Bus Pirate 5 10-pin I/O header | [S/B] |
| REQ-2 | Target | DDR5 DIMM socket | [B] |
| REQ-3 | Level translation | TXS0102 between Bus Pirate I2C and SPD hub I2C | [B] |

## 5. What we care about (in priority order)
1. Long thin board shaped around the DIMM socket: hundreds of unused DIMM pins; only sideband and power connected [B/I].
2. I2C level translation and pull-ups correct for both sides [I].
3. Ground continuity between Bus Pirate and DIMM [I].

## 6. Constraints
- Board length set by the 288-pin DDR5 socket; Bus Pirate connector at one end [B/I].

## 7. Parts
- Used by the reference board (free to change): Amphenol 10160554 DDR5 socket, ME6206A33 LDO, TXS0102, 2 transistors,
  2 LEDs [B].

## 8. Open questions and assumptions
- Upstream text describes the main Bus Pirate, not this adapter; purpose inferred from parts and nets [A].
- Whether HSA address pin is strapped and whether I3C mode is needed [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 26.0 × 154.5 mm, 21 footprints, 201 nets (most are unconnected DIMM pins); silk "PGOOD LED: OFF=OK,
ON=ERROR" [B].
