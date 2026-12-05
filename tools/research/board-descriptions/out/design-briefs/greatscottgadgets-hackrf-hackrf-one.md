# HackRF One: USB-powered half-duplex software-defined radio, 1 MHz to 6 GHz

Corpus id: `greatscottgadgets-hackrf-hackrf-one` · Source: https://github.com/greatscottgadgets/hackrf @ `468c5d93b660` (CERN-OHL-P-2.0) · Evidence: partial

## 1. Goal
A low-cost open-source software-defined radio peripheral for hobbyists and researchers [S]. It connects to a computer
over USB, receives or transmits (half duplex) across a wide RF range and streams baseband samples to host software [S/I].
Success: usable sensitivity and transmit power over roughly 1 MHz to 6 GHz, up to ~20 Msample/s over USB 2.0 high
speed, clean clocking, and operation from USB bus power [I] (the README here gives no specifications; values from
general knowledge of the product, confirm).

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Antenna | bidirectional | RF in/out, optional antenna bias (ANT_BIAS) | ~1 MHz-6 GHz, 50 Ω, ~0-15 dBm TX | SMA | [B/I] |
| Clock in | in | external 10 MHz reference (REF_IN) | CMOS / sine | SMA | [B/I] |
| Clock out | out | 10 MHz reference out | CMOS | SMA | [B] |
| USB | bidirectional | host data, power | USB 2.0 high speed 480 Mbit/s, 90 Ω; 5 V ~0.5 A | micro USB B | [B/I] |
| Expansion headers | bidirectional | GPIO, SGPIO, I2S, SD card, ADC, CPLD bank, LEDs | 3.3 V / 1.8 V logic | pin headers | [B] |
| Buttons | in | DFU and reset | — | 2 tactile switches | [B] |

## 3. Power
- Source: USB VBUS 5 V (VBUS/VIN nets), optional battery/VBAT for RTC [B/I].
- TPS62410 dual buck (2.25 MHz class) makes 3.3 V and 1.8 V rails [B/I]; switchable analog supply (VAA_ENABLE) for the
  RF section; RF amplifier supplies switched on/off (RX_AMP_PWR, TX_AMP_PWR) [B].
- Antenna bias power output switch [B].
- TVS on USB [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | open-source SDR platform | [S] |
| REQ-2 | Frequency range | ~1 MHz-6 GHz | [I] |
| REQ-3 | Sample rate | up to ~20 Msps, 8-bit I/Q | [I] |
| REQ-4 | Host interface | USB 2.0 high speed | [B/I] |
| REQ-5 | Duplex | half duplex (shared antenna port, RF switches) | [I] |

## 5. What we care about (in priority order)
1. RF signal chain: 50 Ω controlled-impedance paths (coplanar waveguide over ground) from SMA through RF switches
   (SKY13453/SKY13317), RX and TX amplifiers (MGA-81563), filters, RFFC5072 mixer/synthesizer and MAX2837 transceiver;
   continuous ground, via fencing, matched lengths of differential baseband (RXBB/TXBB I/Q) [B/I].
2. Isolation between RX and TX paths and between synthesizers: the shield frame encloses the RF section; LO leakage and
   spurs are the victims [B/I].
3. Clocking: SI5351C clock generator distributes clocks to transceiver, mixer, ADC/DAC (MAX5864) and MCU; phase noise
   and spurs matter; external 10 MHz in/out [B/I].
4. Mixed-signal boundary: MAX5864 8/10-bit ADC/DAC between analog I/Q and CPLD/MCU digital bus (DA*/DD*); keep digital
   edges away from analog baseband [B/I].
5. Power noise: the TPS62410 buck switching at ~2 MHz must not couple into the RF synthesizer and LNA supplies;
   filtered and switched analog rails [I].
6. USB 2.0 HS pair: 90 Ω differential to the LPC43xx MCU [I].

## 6. Constraints
- Fits the HackRF One enclosure: SMA connectors and USB on board edges, six mounting holes [B/I].
- RF shield frame over the RF section [B].
- USB bus powered [I].

## 7. Parts
- Required or named by the source: none in the provided text [S].
- Used by the reference board (free to change): MAX2837 transceiver, RFFC5072 mixer/synth, MAX5864 ADC/DAC, SI5351C
  clock generator, NXP LPC43xx MCU and Xilinx CoolRunner-II CPLD (inferred from nets), W25Q80 SPI flash, TPS62410
  dual buck, SKY13453/SKY13317 RF switches, MGA-81563 amplifiers, low/high-pass filters, BMI shield frame,
  SMA connectors, micro USB [B/I].

## 8. Open questions and assumptions
- Target TX power and RX noise figure [A].
- Exact frequency plan and filter cut-offs (LP/HP filters around the mixer) [A].
- Total USB current in TX mode (should stay within 500 mA) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 120.0 × 75.0 mm, 437 footprints, 379 nets; 87 resistors, 170 capacitors, 13 inductors, 10 diodes,
9 transistors; 6 mounting holes [B].
