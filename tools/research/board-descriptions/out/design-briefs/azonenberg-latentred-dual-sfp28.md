# LATENTRED dual SFP28 adapter: two 25G SFP28 cages on a mezzanine for an Ethernet switch

Corpus id: `azonenberg-latentred-dual-sfp28` · Source: https://github.com/azonenberg/latentred @ `c1cb6a079957` (BSD-3-Clause) · Evidence: partial

## 1. Goal
LATENTRED is an open 48-port 1000BASE-T switch with two 25G SFP28 uplinks, driven by a Kintex UltraScale+ FPGA on a
switch-engine board [S]. This small board carries the two SFP28 uplink cages and connects them to the switch engine
through a high-speed board-to-board connector (silk: "ARF6 to dual SFP28") [B/I]. Success: both 25.78 Gb/s uplinks pass
traffic error-free and module management (I2C, presence, LOS, fault) reaches the host [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| SFP28 x2 | bidirectional | 25GBASE optical/DAC uplinks; TX/RX pairs per port | 25.78 Gb/s NRZ, 100 Ω diff [I] | dual (stacked or ganged) SFP cage | [S/B] |
| Host link | bidirectional | TX0/1, RX0/1 pairs, 3V3, I2C | 25.78 Gb/s per lane | Samtec ARF6 high-speed connector | [B] |
| Management | bidirectional | SFP I2C (2 buses), MOD_ABS, RX_LOS, TX_FAULT, TX_DISABLE, RS0/RS1 via an I2C GPIO expander | 3.3 V | 10-pin PicoBlade | [B] |
| Status LEDs | out | 4 link/activity LEDs | — | LEDs | [B] |

## 3. Power
- 3.3 V in from the host; each cage gets filtered VCCT/VCCR supplies (SFPx_VDD_TX, SFPx_VDD_RX) per the SFF-8431
  recommended pi filter (inductor + capacitors) [B/I]. SFP28 modules draw up to ~1-1.5 W each [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Uplinks | 2x 25G SFP28 | [S] |
| REQ-2 | Host interface | ARF6-series board-to-board connector to the switch engine | [B] |
| REQ-3 | Module management | per-port I2C and SFF control/status pins | [B/I] |

## 5. What we care about (in priority order)
1. 25 Gb/s lanes (4 differential pairs): 100 Ω differential, minimal discontinuities at connector and cage pads,
   via stubs back-drilled or avoided, tight intra-pair skew, and loss budget per SFF-8431/IEEE 802.3by [I].
2. SFP supply filtering: per-port VCCT/VCCR filters keep module transmitter/receiver supplies quiet [B/I].
3. Low-speed management and LED lines kept clear of the high-speed lanes [I].
4. Module heat: SFP28 cages dissipate ~1-1.5 W each into the airflow [I].

## 6. Constraints
- Narrow mezzanine that fits the switch chassis; cages at the front edge [I].
- Mounted with 4-40 clearance holes [B].

## 7. Parts
- Required or named by the source: SFP28 cages [S].
- Used by the reference board (free to change): Molex dual zSFP+ host cage, Samtec ARF6-08 connector, Molex PicoBlade
  10-pin, TCA6424A I2C GPIO expander [B].

## 8. Open questions and assumptions
- Is the management connector separate from the ARF6 by design (ARF6 carries only lanes and power) [A]?
- Cage stacking (1x2 ganged vs 2x1 stacked) and front panel position [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 89.0 × 19.5 mm, 50 footprints, 65 nets; 20 resistors, 14 capacitors, 4 inductors, 4 LEDs; silk
"LATENTRED ARF6 to dual SFP28, v0.1 2025-05-31" [B].
