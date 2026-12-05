# YARD Stick One: USB sub-1 GHz transceiver dongle with switchable TX/RX amplifiers

Corpus id: `greatscottgadgets-yardstick-yardstickone` · Source: https://github.com/greatscottgadgets/yardstick @ `2e6516c33090` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A USB stick that lets a computer transmit and receive digital radio signals below 1 GHz (sub-GHz ISM bands, e.g.
300-348, 391-464, 782-928 MHz) for wireless experimentation and security research [S/I]. The CC1111 radio SoC talks
to the host over USB; RF switches select a transmit amplifier, receive amplifier or bypass path to an SMA antenna
port [B/I]. Success: clean transmit and sensitive receive across the bands, USB device enumerates [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB | bidirectional | host link and 5 V power | USB 2.0 FS 12 Mb/s, 90 Ω; VBUS 5 V ≤ 500 mA | USB-A plug at the board end | [B/I] |
| Antenna | RF in/out | 50 Ω RF, sub-1 GHz, TX up to ~+20 dBm with amp [I] | SMA edge connector | [B] |
| Expansion / debug | bidirectional | CC1111 port pins P0/P1, debug (DD, DC, RESET_N) | 3.3 V | 2x7 header, test pads | [B] |

## 3. Power
VBUS 5 V from USB; LDO (AP7313, 3.3 V) to +3V3 for the CC1111, RF switches and amplifiers [B/I]. Antenna-port bias
(ANT_BIAS_EN_N, switched by a small MOSFET) can feed DC to an external active antenna [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Radio | CC1111 sub-1 GHz SoC with USB | [B] |
| REQ-2 | RF path | selectable TX amp, RX LNA and bypass, low-pass filter, SMA | [B] |
| REQ-3 | Host interface | USB device, powered by USB | [S/B] |

## 5. What we care about (in priority order)
1. RF path: 50 Ω controlled-impedance line (grounded coplanar over a solid ground layer) from CC1111 balun/match
   through SKY13251 switches, amplifiers and the LPF to the SMA; via fence and keep the path short [I].
2. Harmonic suppression: LPF must stay isolated from the amplifier input so TX harmonics do not couple around it [I].
3. 48 MHz crystal for the CC1111: short, guarded, away from the RF output [B/I].
4. Supply decoupling of the TX amplifier (current peaks of tens to ~100 mA during TX) to keep the 3V3 clean for the
   synthesiser [I].
5. USB FS pair 90 Ω, short from the USB-A plug [I].

## 6. Constraints
- Stick form factor with the USB-A plug on one end and the SMA on the other [B/I].
- Shielded USB-A connector shell grounded [B].

## 7. Parts
- Used by the reference board (free to change): TI CC1111, 2× SKY13251 SP3T-class RF switches, TX and RX amplifier
  blocks, LPF, AP7313 LDO, 2× SSM6L36FE dual MOSFETs, 48 MHz crystal, USB-A plug, edge SMA [B].

## 8. Open questions and assumptions
- Exact amplifier parts and output power (the board uses generic TX_AMP/RX_AMP symbols) [A].
- Upstream text is support boilerplate; bands and power are from general knowledge of the product [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 61.47 × 18.69 mm, 83 footprints, 65 nets; 17 resistors, 35 capacitors, 2 inductors, 4 diodes, 2
transistors; title "YARD Stick One" [B].
