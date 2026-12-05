# Eurorack PMOD R3.5: 3HP audio/CV interface module between Eurorack synthesizers and FPGA boards

Corpus id: `apfaudio-eurorack-pmod-eurorack-pmod-pcb` · Source: https://github.com/apfaudio/eurorack-pmod @ `ddb9aa92fab7` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A 3HP Eurorack module that plugs into an FPGA development board via PMOD and gives it 4 DC-coupled inputs and 4
DC-coupled outputs at Eurorack signal levels, so the FPGA can process audio and control voltages [S]. Users are
synth makers and FPGA developers. Success: low-noise, DC-accurate conversion up to 192 kHz / 32-bit, jack-insertion
detection, per-output LEDs and touch sensing on unused jacks [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| 4 × input jacks | in | DC-coupled audio / CV | Eurorack ±5..±10 V class [I], scaled to codec range | 3.5 mm PJ-324M0 jacks | [S/B] |
| 4 × output jacks | out | DC-coupled audio / CV, mute stage | ±5..±10 V class [I] | 3.5 mm jacks | [S/B] |
| PMOD | bidirectional | I2S-style audio (MCLK, BICK, LRCK, SDIN, SDOUT), I2C, mute | 3.3 V logic, up to 192 kHz fs | 2x6 right-angle header | [S/B] |
| Eurorack power | in | ±12 V | ±12 V, tens of mA [I] | 2x5 header | [B] |
| FFC 14-pin | bidirectional | alternative ribbon to FPGA board [I] | 3.3 V | 0.5 mm FFC | [B] |
| LEDs | out | red/green per output, PWM | — | 8 bicolour LEDs | [S/B] |

## 3. Power
- Eurorack ±12 V in [B]; AZ1117 3.3 V LDO for digital; a separate onboard 3.3 V regulator for the analog domain
  (+3.3VA) added in R3.5 for noise and DC tracking [S/B]; -VCOM reference rail for the op-amp level shifting [B].
- PMOD also carries 3.3 V (VDD) from the FPGA board [B/I].
- Reset supervisor TCM809 (2.93 V) [B]. Reverse-polarity protection on the Eurorack header expected [I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Panel width | 3HP Eurorack, depth 35 mm with both ribbons attached | [S] |
| REQ-2 | Channels | 4 in + 4 out, DC-coupled | [S] |
| REQ-3 | Sample rate / depth | up to 192 kHz / 32 bit | [S] |
| REQ-4 | Codec | AK4619VN | [B] |
| REQ-5 | Jack detection | on all input and output jacks | [S] |
| REQ-6 | Calibration storage | EEPROM with unique ID | [S] |
| REQ-7 | Touch sensing | on unused jacks, 16-channel touch IC | [S] |
| REQ-8 | Output mute | 4 JFETs driven by ~MUTE (HIGH = unmuted) | [S] |

## 5. What we care about (in priority order)
1. Analog noise and DC accuracy: the codec analog front end, the op-amp scaling stages (TL074/TL072) and the analog
   3.3 V rail must stay quiet; separate analog supply; keep digital audio clocks (MCLK up to ~24.6 MHz, BICK) and the
   LED PWM away from analog inputs [S/I].
2. Grounding: mixed-signal ground between codec analog and digital sides and the ±12 V return; avoid LED and digital
   return currents through analog reference [I].
3. Touch sensing: CY8CMBR3116 capacitive lines to the jack sleeves/tips are high-impedance and sensitive to parasitic
   capacitance and coupling [S/I].
4. Mechanics: 3HP (~15 mm) panel with jacks on the front edge and power/PMOD connectors on the rear; tall narrow board [S].
5. Power entry: ±12 V with protection and the LDO dissipation (12 V to 3.3 V drop) [I].

## 6. Constraints
- Eurorack 3HP, 3U height; jacks aligned to the front panel; module depth 35 mm including cables [S].
- Matching front panel is part of the project [S].

## 7. Parts
- Required or named by the source: 16-channel touch IC, calibration EEPROM, 4 mute JFETs, extra analog 3.3 V regulator [S].
- Used by the reference board (free to change): AK4619VN codec, 2 × TL074 + TL072, PCA9557 I/O expander, PCA9635 LED
  driver, CY8CMBR3116, 24AA025UID EEPROM, AZ1117-3.3, TCM809, LTV-357T optocoupler, PJ-324M0 jacks [B].

## 8. Open questions and assumptions
- Exact input/output voltage range and the scaling ratio [A].
- Current draw on ±12 V [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 31.73 × 110.0 mm, 155 footprints, 147 nets; 63 resistors, 31 capacitors, 16 LEDs; silk
"euro-pmod r3.5" [B].
