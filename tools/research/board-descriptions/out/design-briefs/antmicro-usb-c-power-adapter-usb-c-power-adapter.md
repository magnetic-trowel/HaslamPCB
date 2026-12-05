# Antmicro USB-C Power Delivery Adapter: 20 V USB PD sink to 12 V 55 W supply

Corpus id: `antmicro-usb-c-power-adapter-usb-c-power-adapter` · Source: https://github.com/antmicro/usb-c-power-adapter @ `4d3e9e289a29` (Apache-2.0) · Evidence: rich

## 1. Goal
A small power module that negotiates 20 V from a USB-C Power Delivery charger and converts it to a regulated 12 V
at 55 W continuous for a stand-alone GPU adapter board, plus small 5 V and 3.3 V outputs [S]. The user powers a
bench or desktop setup from a common laptop-class PD supply (>60 W recommended) [S]. Success: 12 V at 55 W without
overheating (75 W with forced air), correct PD contract, protection against overload and over-temperature [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | in | PD source, CC1/CC2 negotiation | 20 V profile, ~3 A (60 W) | USB-C receptacle (power only) | [S/B] |
| 12 V output | out | main load | 12 V, 55 W (≈4.6 A) continuous, 75 W (≈6.3 A) with active cooling | Molex Nano-Fit 1×2 | [S] |
| 5 V, 3.3 V | out | auxiliary rails | up to 500 mA each | JST-SH (with QWIIC) [A] | [S/B] |
| QWIIC | bidirectional | I2C to STUSB4500 for NVM programming of PD profiles | 3.3 V I2C, 100-400 kHz | JST-SH 1×4 | [S] |
| Status LEDs | out | power-good indications (POWER_OK2/3) | — | 6 LEDs | [B] |

## 3. Power
- Source: USB PD charger, 20 V contract programmed into the STUSB4500 sink controller [S]; VBUS_EN and VBUS_DISCH
  nets show a VBUS load switch and discharge path [B].
- 12 V: Vishay SIC477 synchronous buck (integrated FETs, up to ~10 A class; 55 V in), 20 V → 12 V, 94 % efficiency
  stated [S]; switching frequency set by the 12V_FSW pin resistor (value from board, typically hundreds of kHz;
  confirm from datasheet) [I]; current limit (12V_ILIM), soft start (12V_SS), mode select (12V_MODE) [B].
  Loss at 55 W and 94 %: ≈3.5 W in the buck stage [I].
- 5 V and 3.3 V: two AP62301 synchronous bucks (3 A class parts, used to 500 mA) [S/B].
- Protection: overload (current limit) and over-temperature [S]; TVS2200 surge diodes on VBUS and outputs, TPD4E02B04
  ESD array on CC/I2C [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Output | 12 V, 55 W continuous; 75 W with active cooling | [S] |
| REQ-2 | Input | USB-C PD, 20 V profile, supply >60 W recommended | [S] |
| REQ-3 | Main converter | Vishay SIC477 buck, ~94 % efficiency | [S] |
| REQ-4 | PD controller | ST STUSB4500 sink | [S] |
| REQ-5 | Auxiliary rails | 5 V and 3.3 V, 500 mA each | [S] |
| REQ-6 | Configuration | QWIIC (I2C) for PD profile programming | [S] |
| REQ-7 | Output connector | Molex Nano-Fit | [S] |
| REQ-8 | Protection | overload and over-temperature | [S] |

## 5. What we care about (in priority order)
1. 12 V buck power stage: 20 V in, ~4.6-6.3 A out; the input-capacitor/switch hot loop sets EMI and ringing; the
   switch node (SW) carries 20 V edges at the switching frequency [S/I].
2. Heat: ~3.5-5 W loss concentrated in the SIC477 and inductor on a very small board; copper must spread it, and
   active cooling is assumed above 55 W [S/I].
3. High-current paths: VBUS input (~3 A) and the 12 V output (~6 A) to the Nano-Fit connector; copper width and
   via count for the current [I].
4. Feedback and sense: 12V_SNS/FB divider and the current-limit network are noise-sensitive analog nodes [I].
5. Auxiliary bucks: two small AP62301 converters (switching ~500 kHz class, confirm from datasheet) [I].
6. USB-C: CC lines to the STUSB4500 are low speed; no data lines needed [B/I].

## 6. Constraints
- Narrow module form factor designed to pair with Antmicro's Thunderbolt-to-GPU adapter [S].
- 75 W rating assumes forced air [S].

## 7. Parts
- Required or named by the source: SIC477 buck, STUSB4500 PD sink, Molex Nano-Fit output, QWIIC connector [S].
- Used by the reference board (free to change): AP62301 ×2, TVS2200 ×3, TPD4E02B04, GCT USB4105 USB-C, JST-SH 1×4 ×2 [B].

## 8. Open questions and assumptions
- Switching frequency chosen for the SIC477 [A].
- Pinout of the second JST-SH connector (5 V/3.3 V out) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 21.89 × 52.48 mm, 124 footprints, 70 nets; 36 resistors, 44 capacitors, 3 inductors, 6 LEDs [B].
