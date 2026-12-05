# psdaptwor (psvr2-pc): USB-C to DisplayPort/USB3/power adapter for the PlayStation VR2 headset on PC

Corpus id: `pcbcorpus-swyter-psdaptwor-psvr2-pc` · Source: https://github.com/Swyter/psdaptwor @ `852b5b38cde3` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
An adapter that lets a PlayStation VR2 headset work on a PC: it splits the headset's single USB Type-C into DisplayPort
video, USB 3 data and power, and intercepts the DP-AUX/SBU and CC side-channels so an RP2040 can emulate the signalling
the headset expects [S]. Target size ~63 × 102 mm, cost under 50 EUR [S]. Success: the headset enumerates and displays
over DP, USB data works, and the AUX/CC emulation satisfies the headset [S/I]. (Upstream calls it non-functional/WIP) [S].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Headset USB-C (HMD) | bidirectional | DP main lanes, USB2, AUX, CC, VBUS (incl. 12 V) | DP HBR2/3 lanes; USB 2.0; 12 V power | USB-C receptacle | [S/B] |
| PC DisplayPort | in | DP video + AUX + HPD (ML0/ML1, PC_AUX) | DP main link, 100 Ω diff | DP connector | [S/B] |
| PC USB 3 (micro-B) | bidirectional | SuperSpeed data (SSTX/SSRX) + USB2 | 5 Gbit/s, 90 Ω diff | USB3 micro-B | [S/B] |
| DC barrel jack | in | 12 V supply for the headset | 12 V, a few A [I] | barrel jack with switch | [S/B] |
| RP2040 | — | AUX/CC/LVDS emulation controller | — | — | [S/B] |
| Debug | in | SWD | — | header | [B] |
| LEDs | out | orientation / ready status | — | 3 LEDs | [B] |

## 3. Power
- 12 V from the barrel jack feeds the headset VBUS path (HMD_ENABLE_VBUS_12V), with voltage sense; 5 V from the PC USB3
  (PC_VBUS_5V); AMS1117 3.3 V LDO for logic; RP2040 1.1 V core [B/I]. Load switches gate headset VBUS [B/I].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | split headset USB-C into DP + USB3 + power, emulate AUX/CC/SBU | [S] |
| REQ-2 | Controller | RP2040 with QSPI flash | [S/B] |
| REQ-3 | Type-C control | FUSB302 CC/PD controller | [S/B] |
| REQ-4 | AUX/LVDS buffers | SN65MLVD200 differential transceivers | [B] |
| REQ-5 | Dimensions | ~63 × 102 mm | [S] |
| REQ-6 | USB3 impedance | 90 Ω ±7 Ω (stated on silk) | [S/B] |

## 5. What we care about (in priority order)
1. DisplayPort main-link lanes (PC side ML0/ML1 and the headset side): 100 Ω differential, HBR2/3 rates, matched, AC
   coupling, minimal stubs [S/I].
2. USB 3 SuperSpeed pairs (SSTX/SSRX): 90 Ω ±7 Ω differential (fab note), short and matched [S/B].
3. DP-AUX and inner-AUX differential pairs, CC/SBU side channels into the FUSB302 and RP2040: controlled impedance,
   termination nets present [S/B].
4. 12 V power path and VBUS switching to the headset, with sense and load switches; keep switching away from AUX [B/I].
5. 12 MHz crystal for RP2040; QSPI flash short [B].
6. Board size fits in hand (~63 × 102 mm) with connectors on edges [S].

## 6. Constraints
- Dimensions ~63 × 102 mm; connectors (headset USB-C, DP, USB3 micro-B, barrel jack) on the edges [S].
- Explicitly a work-in-progress first electronics project [S].

## 7. Parts
- Required or named by the source: RP2040, FUSB302, DisplayPort and USB-C/USB3 connectors [S].
- Used by the reference board (free to change): RP2040, W25Q128JV, FUSB302B01, AMS1117-3.3, 2 × SN65MLVD200,
  12 MHz crystal, barrel jack [B].

## 8. Open questions and assumptions
- Exact DP link rate and how DP is extracted from the headset's Type-C alt mode [A].
- Headset power current at 12 V [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 101.3 × 63.5 mm, 135 footprints, 102 nets; 41 resistors, 24 capacitors, 7 transistors, 3 LEDs; silk
notes "Target 90Ω ±7Ω impedance matching for USB 3" [B].
