# SparkFun IoT RedBoard RP2350: Arduino R4-format RP2350B board with Wi-Fi/BT radio module and Li-Po charging

Corpus id: `sparkfun-sparkfun-iot-redboard-rp2350-sparkfun-iot-redboard-rp2350` · Source: https://github.com/sparkfun/SparkFun_IoT_RedBoard-RP2350 @ `46926c417395` (CC-BY-SA-4.0) · Evidence: rich

## 1. Goal
A wireless prototyping board in the Arduino Uno R4 form factor combining the Raspberry Pi RP2350B MCU with the
Raspberry Pi RM2 radio module (Wi-Fi 4, Bluetooth 5.2), for makers and developers building IoT projects [S]. It runs
from USB-C, a barrel jack or a Li-Po cell it can charge, and adds flash, PSRAM, microSD, Qwiic and an HSTX ribbon
connector [S]. Success: radio works, battery runs and charges, all Arduino-header signals and HSTX reach their
connectors [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | power and RP2350 USB 1.1 device/host | USB full speed, 90 Ω diff; 5 V | USB-C receptacle | [S/B] |
| Barrel jack | in | DC input (VIN) | ~6-22 V [I, confirm from AP63357 rating 3.8-32 V] | SMD power jack | [B] |
| Li-Po | in/out | battery power and charging | 3.7 V nominal, 4.2 V charge | JST 2 mm 2-pin | [S/B] |
| Arduino R4 headers | bidirectional | GPIO, A0-A5, UART, I2C, SPI, power | 3.3 V logic | female headers + matching 0.1" PTH | [S] |
| Qwiic | bidirectional | I2C | 3.3 V | JST SH 4-pin right-angle | [S/B] |
| HSTX | out | 8 high-speed transmit lines (IO12-19) | RP2350 HSTX, up to ~300 Mbps/line [I] | 22-pin 0.5 mm FPC | [S/B] |
| Debug | bidirectional | SWD (SW.CLK, SW.DIO) | 3.3 V | JST 1 mm 3-pin | [S/B] |
| microSD | bidirectional | storage (SPI) | 3.3 V | microSD slot | [S] |
| Buttons, LEDs | in/out | USER, BOOT, RESET buttons; RGB LED (WS2812-type), status LEDs | — | — | [B] |
| Radio | RF | Wi-Fi 4 / BT 5.2 | 2.4 GHz | RM2 module with antenna | [S] |

## 3. Power
- Sources: USB VBUS, barrel jack VIN (AP63357 3.5 A synchronous buck to 5 V, ~1.1 MHz [I]), Li-Po; LM66200 ideal-diode
  ORing between sources [B].
- MCP73831 Li-Po charger (linear, up to 500 mA) and MAX17048 fuel gauge [B].
- Two RT9080 3.3 V LDOs: one for logic, one switched peripheral rail (3.3V_P, PERI_POW) [B]. RP2350 core 1.1 V from its
  internal regulator (needs its inductor) [B/I].
- VIN measurement divider (VIN_MEAS) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | RP2350B (48 GPIO) | [S] |
| REQ-2 | Radio | Raspberry Pi RM2 over SPI | [S] |
| REQ-3 | Memory | 16 MB flash + 8 MB PSRAM on QSPI | [S] |
| REQ-4 | Form factor | Arduino R4 (Uno) footprint and header pinout | [S] |
| REQ-5 | Battery | Li-Po power and charging | [S] |
| REQ-6 | Connectors | microSD, Qwiic, 22-pin HSTX FPC, 3-pin debug | [S] |
| REQ-7 | Fab notes | 1 oz outer copper, lead-free HASL | [B] |

## 5. What we care about (in priority order)
1. RF: RM2 module antenna at a board edge with copper keep-out beneath and around it [I].
2. QSPI bus: flash and PSRAM share QSPI at up to ~133 MHz; short, matched traces, chip selects separate [I].
3. RP2350 internal switching regulator: its inductor and caps form a hot loop at the chip; quiet layout matters for
   ADC accuracy [I, confirm from the RP2350 hardware design guide].
4. Buck converter from VIN: AP63357 hot loop and switch node away from radio and analog inputs [I].
5. HSTX lines: matched lengths to the FPC connector [I].
6. USB pair 90 Ω, with ESD [I].

## 6. Constraints
- Arduino Uno R4 outline, mounting holes and header positions [S].
- Shared pinout on female headers and adjacent PTH rows [S].

## 7. Parts
- Required or named by the source: RP2350B, RM2 module, 16 MB flash, 8 MB PSRAM, microSD, Qwiic [S].
- Used by the reference board (free to change): W25Q128JV, APS6404L, AP63357, LM66200 (2), RT9080-3.3 (2),
  MCP73831, MAX17048, 12 MHz crystal [B].

## 8. Open questions and assumptions
- Maximum barrel-jack voltage [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 68.58 × 58.42 mm, 248 footprints, 128 nets; 35 resistors, 36 capacitors, 3 inductors, 5 LEDs [B].
