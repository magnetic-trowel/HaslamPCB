# Hack Club Reflow badge: wearable RP2040 name badge with an e-paper display

Corpus id: `hackclub-reflow-badge` · Source: https://github.com/hackclub/reflow @ `6dadb13b52c5` (MIT) · Evidence: thin

## 1. Goal
A wearable ID-card style badge that shows a name and other content on an e-ink display [S]. The parts suggest an RP2040
driving an SPI e-paper panel with a microSD card for images, powered over USB-C [B/I]. Success: the display updates
reliably and the badge is programmable over USB [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| USB-C | bidirectional / in | power and programming | USB 2.0 FS, 90 Ω diff; 5 V | USB-C receptacle | [B] |
| e-paper | out | SPI display (eCLK, eMOSI, eCS, eDC, eRST, eBUSY) with booster (GDR, PREVGH/PREVGL) | 3.3 V logic, ±15-20 V gate drive [I] | FPC connector [I] | [B] |
| microSD | bidirectional | SPI storage | 3.3 V | microSD socket | [B] |
| Buttons | in | BOOTSEL and user | — | 2 tactile | [B] |
| GPIO | bidirectional | spare RP2040 pins, SPI-I2C bridge (SC18IS606) [B] | 3.3 V | pads | [B/I] |

## 3. Power
- 5 V from USB-C, AP2112K 3.3 V LDO, RP2040 1.1 V internal core [B]. USBLC6 ESD [B].
- e-paper booster: inductor + diodes generate the panel's high-voltage gate rails [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Display | e-ink | [S] |
| REQ-2 | Wearable | badge form, worn like an ID card | [S] |
| REQ-3 | Design rule | board passes DRC with 0 errors (program rule) | [S] |

## 5. What we care about (in priority order)
1. e-paper booster loop (inductor, switch, diodes) and its high-voltage gate rails: switching loop small, kept off the
   SPI lines [I].
2. RP2040 essentials: 12 MHz crystal, QSPI flash bus short, core decoupling [B/I].
3. USB D+/D- 90 Ω with ESD [B/I].

## 6. Constraints
- Badge form with lanyard hole [A]. 2-layer low-cost fab [I].

## 7. Parts
- Required or named by the source: e-ink display [S].
- Used by the reference board (free to change): RP2040, W25Q16JV, AP2112K-3.3, USBLC6-2P6, SC18IS606, GCT USB4105
  USB-C, Molex microSD [B].

## 8. Open questions and assumptions
- Display size and model, battery or not [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 73.0 × 41.0 mm, 68 footprints, 91 nets; 17 resistors, 29 capacitors, 1 inductor [B].
