# DonConIOmini: piezo-trigger conditioning board for an RP2040-Zero Taiko drum controller

Corpus id: `pcbcorpus-ravinrabbid-doncon2040-donconiomini` · Source: https://github.com/ravinrabbid/DonCon2040 @ `f6edcc2edcf1` (MIT) · Evidence: partial

## 1. Goal
A carrier for a Waveshare RP2040-Zero (or RP2350-Zero) that turns the four piezo impact sensors of a DIY Taiko no
Tatsujin arcade-style drum into clean hit signals for the controller firmware [S]. The conditioning circuit follows the
original arcade I/O board, but in SMD form for lower noise, and an external ADC replaces the RP2040's noisy internal
ADC [S]. Users are rhythm-game hobbyists building drums for consoles and PCs. Success: every hit on the four zones
(Don left/right, Ka left/right) is detected with consistent sensitivity and no cross-talk or false triggers [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Piezo inputs x4 | in | Sensatec GSS-4S piezo impact sensors | volts-level spikes, high impedance | JST PH 2-pin | [S/B] |
| Pad / buttons | in | extra controls | — | JST PH 5-pin | [B] |
| I2C | bidirectional | additional buttons via external I2C GPIO | 3.3 V | (shared connector) [A] | [S/B] |
| USB | bidirectional / power in | controller link to console/PC | USB full speed | on the RP2040-Zero module | [S/I] |

## 3. Power
- 5 V from the RP2040-Zero's USB [I].
- A CRV1D0512SC 1 W DC-DC module (5 V in, ±12 V out, isolated type used as a bipolar supply [I]) makes ±12 V for the
  TL074 conditioning amplifiers (nets +12V, -12V) [B].
- MCP1541 4.096 V reference for the MCP3204 ADC [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Channels | 4 piezo triggers | [S/B] |
| REQ-2 | MCU | Waveshare RP2040-Zero or RP2350-Zero module | [S] |
| REQ-3 | Conversion | external ADC (MCP3204, 12-bit, 4 ch) via a level shifter; option to skip and use internal ADC | [S/B] |
| REQ-4 | Gain tuning | per-pad feedback resistor and input capacitor adjustable for sensitivity | [S] |

## 5. What we care about (in priority order)
1. Analog conditioning noise: each piezo channel (protection diodes, filter, TL074 amplifier/peak detector) must stay
   quiet and isolated from its neighbours and from digital edges; analog ground separate from the MCU's [S/I].
2. ADC accuracy: 4.096 V reference decoupled at the ADC; SPI to the MCU through a TXB0104 translator kept away from the
   analog front end [B/I].
3. Supply: the ±12 V DC-DC module's switching ripple must not reach the amplifier inputs; filter the rails at the
   op-amps [I].

## 6. Constraints
- RP2040-Zero module socketed or soldered on the board [S].
- Mainly SMD parts [S].

## 7. Parts
- Required or named by the source: Waveshare RP2040-Zero/RP2350-Zero; Sensatec GSS-4SA/4SC piezo sensors (off board)
  [S].
- Used by the reference board (free to change): 2x TL074, MCP3204, MCP1541 reference, TXB0104, CRV1D0512SC
  ±12 V DC-DC module, JST PH connectors [B].

## 8. Open questions and assumptions
- Whether the DC-DC module's output common is tied to the logic ground (likely, as a bipolar supply) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 54.0 × 64.0 mm, 96 footprints, 87 nets; 33 resistors, 20 capacitors, 24 diodes [B].
