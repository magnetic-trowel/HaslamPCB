# LATENTRED PDU: 12 V power distribution board with switched, monitored outputs for an Ethernet switch

Corpus id: `azonenberg-latentred-pdu` · Source: https://github.com/azonenberg/latentred @ `c1cb6a079957` (BSD-3-Clause) · Evidence: thin

## 1. Goal
Distribute the 12 V intermediate bus inside the LATENTRED 48-port Ethernet switch (48 V to 12 V IBC feeding two line
cards and a switch-engine logic board) [S]. The board takes 12 V from the IBC and switches it to line card 1, line
card 2 and the logic board through load switches with current/voltage monitoring and power-good reporting over I2C
[B/I]. Success: each output can be enabled and sequenced, its current measured, and faults isolated without dropping
the other loads [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 12 V from IBC | in | bus power | 12 V, tens of A total [A] | Molex Mini-Fit Jr 8-pin | [B] |
| 12 V to line card 1, 2 | out | switched 12 V | ~5-10 A each [A] | Mini-Fit Jr 4-pin | [B] |
| 12 V logic | out | switched 12 V to switch engine | ~5-12 A [A] | Mini-Fit Jr 8-pin (PCIe 8-pin style) | [B] |
| IBC management (host, device) | both | I2C, enable, standby 3.3 V | 3.3 V | PicoBlade 5-pin ×2 | [B] |

## 3. Power
- 12V0 in; three NCP45560 load switches (ecoSWITCH, ~10 A class, low mΩ) to 12V0_LC1, 12V0_LC2, 12V0_LOGIC [B/I].
- Each output has an INA230 sensing current through a shunt (_P/_N nets) and bus voltage [B].
- 3V3_SB standby rail powers I2C devices [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Outputs | 3 switched 12 V (2 line cards, logic) | [B] |
| REQ-2 | Monitoring | per-output current/voltage over I2C, temperature sensor | [B] |
| REQ-3 | Control | per-output enable, power-good, I/O expander | [B] |

## 5. What we care about (in priority order)
1. 12 V high-current paths from input connector through switch and shunt to each output connector: copper width/pours
   for tens of A total, I²R loss and connector pin current [I].
2. Shunt Kelvin sense pairs (12V0_*_P/N) into each INA230: low-mV signals, keep clear of the switching of other paths [I].
3. Load-switch heat: R_ON × I² per switch (~1 W at 10 A) [I].
4. I2C management bus to the IBC connectors [B].

## 6. Constraints
- Sits in the switch chassis between IBC and loads; connector placement set by chassis cabling [A].

## 7. Parts
- Used by the reference board (free to change): 3× NCP45560, 3× INA230, AT30TS74 temperature sensor, TCA6424A I/O
  expander, Molex Mini-Fit Jr and PicoBlade connectors [B].

## 8. Open questions and assumptions
- Current per output and total; shunt values [A].
- Sequencing requirement between logic and line cards [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 105.0 × 47.0 mm, 46 footprints, 54 nets; silk "12V from IBC / 12V to line card 1 / 12V to line card 2" [B].
