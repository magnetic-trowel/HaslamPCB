# Analog Toolkit r3: STM32G4 dev board and analog-to-USB acquisition tool

Corpus id: `pcbcorpus-jana-marie-analog-toolkit-analog-toolkit` · Source: https://github.com/Jana-Marie/analog-toolkit @ `c97bcc3512fb` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A small STM32G4 development board that also serves as a simple analog acquisition tool over USB, for makers and lab use
[S]. It exposes ADC inputs (single-ended, differential and op-amp/PGA-buffered), DAC and high-resolution timer outputs,
GPIO and serial buses on 2.54 mm headers, with USB-C and a DFU bootloader [S]. Success: clean 12-bit (16-bit
oversampled) ADC readings, working DAC and timers, flashing over USB [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Analog inputs | in | 6 single-ended or 2 differential ADC inputs, 3 PGA-connected channels | 0-3.3 V, 12-bit (16-bit oversampled) | IDC header 2x10 | [S] |
| DAC outputs | out | 2 channels | 0-3.3 V, 12-bit | header | [S] |
| Timer outputs | out | HRTIM channels | 3.3 V, high resolution | header | [S/B] |
| GPIO, UART, I2C | bidirectional | 3 GPIO and serial buses | 3.3 V | IDC headers 2x10, 2x5 | [S] |
| USB-C | bidirectional | USB FS, USB-PD capable (CC1/CC2), power | 90 Ω diff, 5 V | USB-C receptacle | [S/B] |
| Ground tab | — | scope ground clip | — | tab | [S] |
| RGB LED, DFU button | out/in | status, bootloader | — | — | [S/B] |
| Debug | bidirectional | SWD | 3.3 V | TC2030 pads | [B] |

## 3. Power
- 5 V from USB VBUS; AP2204R-3.3 LDO to +3V3; filtered analog rail +3.3VA for the ADC/DAC reference [B].
- USBLC6-4 ESD protection; VBUS measured by ADC (VBUS_ADC) [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | MCU | STM32G4 (G431 stated; G474 on board) | [S/B] |
| REQ-2 | ADC | 12-bit, oversampling to 16-bit | [S] |
| REQ-3 | DAC | 2 × 12-bit outputs | [S] |
| REQ-4 | Connectors | all ports on 2.54 mm headers | [S] |
| REQ-5 | Bootloader | DFU over USB | [S] |

## 5. What we care about (in priority order)
1. ADC accuracy: analog inputs and the +3.3VA reference rail kept quiet — filtered from +3V3, decoupled at VREF+/VDDA,
   analog traces away from USB, LED PWM and HRTIM edges [I].
2. HRTIM outputs: fast edges (sub-ns resolution timer) can couple into analog inputs on the same header [I].
3. USB pair 90 Ω with ESD at the connector; CC pull-downs for PD [I].

## 6. Constraints
- Small board (about 50 × 36 mm), 2.54 mm headers, a grounding tab for a scope clip [S/B].

## 7. Parts
- Required or named by the source: STM32G431 (STM32G4 family), RGB LED [S].
- Used by the reference board (free to change): STM32G474CCU, AP2204R-3.3, USBLC6-4, PTS810 switch, TC2030 [B].

## 8. Open questions and assumptions
- Input protection range on analog pins (assumed 0-3.3 V only) [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 50.0 × 36.0 mm, 85 footprints, 63 nets; silk "STM32G474 Analog toolkit r3" [B].
