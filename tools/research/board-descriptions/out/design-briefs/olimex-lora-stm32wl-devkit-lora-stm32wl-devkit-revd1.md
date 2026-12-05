# Olimex LoRa-STM32WL-DevKIT: LoRa/LoRaWAN development board with on-board debugger and environmental sensors

Corpus id: `olimex-lora-stm32wl-devkit-lora-stm32wl-devkit-revd1` · Source: https://github.com/OLIMEX/LoRa-STM32WL-DevKIT @ `620a8b3229f3` (CERN-OHL-1.2) · Evidence: partial

## 1. Goal
A development board for the STM32WL LoRa system-on-chip with a built-in debugger, plus sensors for light
(photoresistor), temperature and humidity (AHT20) and a 3-axis magnetometer (IIS2MDCTR) [S]. The STM32WL sits on a
separate BB-STM32WL board that plugs into two 1x12 female headers on this carrier [B]. It suits LoRaWAN
node prototyping and teaching [I]. Success: working LoRa link, USB debug/programming, sensors readable over I2C,
and the sensor/UEXT supply switchable by the MCU to save power [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Micro-USB | bidirectional + power | debugger USB (and virtual COM) | USB 2.0 FS 90 Ω; 5 V | micro-USB | [B] |
| Battery | in | 3 V AA battery pack | ~2.0-3.2 V | silk "3V_AA_BATTERY" | [B] |
| BB-STM32WL module | bidirectional | STM32WL board with the radio: power, debug, GPIO, I2C/SPI/UART | 3.3 V | 2× 1x12 female headers | [B] |
| LoRa RF | RF | sub-GHz LoRa | 868/915 MHz [I], up to +22 dBm [I] | on the BB-STM32WL module [I] | [S/I] |
| UEXT | bidirectional | I2C, SPI, UART; switched power (PB12 P-MOSFET) | 3.3 V | header | [S/B] |
| GPIO header | bidirectional | MCU pins | 3.3 V | 1x10 header | [B] |
| Sensors | in | light (PA analog), AHT20, IIS2MDCTR on I2C1 | — | on board | [S/B] |

## 3. Power
- Sources: 5 V USB (5V_USB) and a 3 V AA battery [B].
- Regulator: ME6210A33 LDO, 3.3 V [B].
- Switched sensor/UEXT supply via P-MOSFET (FET2) controlled by PB12 (low = on) [S].
- Load: LoRa TX at +22 dBm draws ~100-120 mA [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU / radio | STM32WL SoC (LoRa), on a plug-in BB-STM32WL board [B] | [S] |
| REQ-2 | Debugger on board | JTAG/SWD over USB | [S] |
| REQ-3 | Sensors | photoresistor, AHT20, IIS2MDCTR | [S] |
| REQ-4 | Switchable supply to UEXT and AHT20, controlled from PB12 (active low P-MOS) | — | [S] |

## 5. What we care about (in priority order)
1. Module headers: the RF path and radio clock live on the plug-in BB-STM32WL board [I]; on this carrier keep
   switching and digital noise away from the module area and give it a solid ground return through the headers [I].
2. Magnetometer accuracy: IIS2MDC is disturbed by currents and magnetic parts; keep it away from current loops,
   inductors and the battery [I].
3. Temperature/humidity sensor reads board heat: keep AHT20 away from the LDO and MCU [I].
4. USB FS pair (90 Ω) to the debugger MCU [B].

## 6. Constraints
- 2-layer board; Olimex devkit form with UEXT [B/S].

## 7. Parts
- Required or named by the source: STM32WL, AHT20, IIS2MDCTR, photoresistor [S].
- Used by the reference board (free to change): STM32L052K8U3 (debugger MCU [I]), ME6210A33PG, micro-USB, 1x10 header,
  2× 1x12 female headers for the BB-STM32WL module, UEXT 2x5 header, 2 buttons [B].

## 8. Open questions and assumptions
- Frequency band (868 vs 915 MHz) and antenna arrangement on the BB-STM32WL module [A].
- Board is marked partially routed in the corpus [B].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 58.42 × 55.88 mm, 69 footprints, 66 nets; 19 resistors, 13 capacitors, 1 inductor, 4 diodes;
silk "LoRa-STM32WL-DevKIT Rev.D", "3V_AA_BATTERY", "C13 manually mounted" [B].
