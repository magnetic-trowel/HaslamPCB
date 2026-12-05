# SC14CVMDECT devboard: breakout and USB-serial board for the Renesas DECT module

Corpus id: `pcbcorpus-funkeleinhorn-sc14cvmdect-devboard-sc14cvmdect-devboard` · Source: https://github.com/funkeleinhorn/sc14cvmdect-devboard @ `1e5ffbd8f1b2` (CERN-OHL-S-2.0) · Evidence: partial

## 1. Goal
An open development board for the Renesas SC14CVMDECT DECT radio module, used with open-source DECT software
(redected.org) [S]. It powers the module from USB-C, gives it a USB-serial console, and breaks out its pins to headers
[B/I]. Success: the module runs and is programmable over USB, all pins accessible, antenna path unobstructed [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional | 5 V power, FT230X USB-serial to the module | USB 2.0 full speed, 90 Ω diff | USB-C receptacle | [B] |
| Module breakout | bidirectional | module pins | 1.8 V / 3.3 V logic [A] | 2 × 1x18, 1x8, 1x3 headers | [B] |
| DECT radio | RF | 1.88-1.93 GHz DECT | module antenna | on module | [I] |
| Button, LEDs | in/out | reset/user, status | — | — | [B] |

## 3. Power
- 5 V VBUS to TLV1117LV33 LDO (+3V3) and MIC5317 1.8 V LDO; silk notes the 1.8 V regulator fixes a Rev 0.1 issue and is
  untested in hardware [B]. DECT TX bursts draw peak current, so supply decoupling matters [I].
- Corpus tags list a battery, but no battery connector is named [B/A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Module | Renesas SC14CVMDECT | [S] |

## 5. What we care about (in priority order)
1. RF: the module's antenna needs ground and copper clearance per the module datasheet, at a board edge [I].
2. Supply: LDOs sized for DECT burst currents, decoupled at the module [I].
3. USB pair 90 Ω [I].

## 6. Constraints
- 2.54 mm headers for breadboard use [B].

## 7. Parts
- Required or named by the source: SC14CVMDECT [S].
- Used by the reference board (free to change): FT230XQ, TLV1117LV33, MIC5317-1.8, JAE DX07 USB-C [B].

## 8. Open questions and assumptions
- Module I/O voltage and whether a battery input exists [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 80.0 × 90.0 mm, 96 footprints, 75 nets [B].
