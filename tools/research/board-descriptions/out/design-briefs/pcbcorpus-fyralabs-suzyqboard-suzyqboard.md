# SuzyQ board: USB-C debug cable adapter for Chromebook closed-case debugging (CCD)

Corpus id: `pcbcorpus-fyralabs-suzyqboard-suzyqboard` · Source: https://github.com/FyraLabs/suzyqboard @ `c892c9b8715e` (GPL-3.0-only) · Evidence: partial

## 1. Goal
A tiny adapter equivalent to Google's SuzyQ cable: plugged into a Chromebook's USB-C port it presents the Debug
Accessory Mode resistor signature on CC so the Chromebook exposes its CCD debug USB device, which the user's host PC
reaches through a second USB-C receptacle [S/I]. It is used to unbrick, debug and flash Chromebooks (e.g. with
coreboot) [S]. Success: the Chromebook enters debug-accessory mode and the host sees the CCD USB device [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Chromebook side | bidirectional | USB 2.0 D+/D- (from the flipped SBU/D pins in debug mode), CC1/CC2 with Rd resistors, VBUS | USB 2.0 full/high speed | USB-C plug (24-pin) | [S/B] |
| Host side | bidirectional | USB 2.0 D+/D-, VBUS, CC pull-downs | USB 2.0 | USB-C receptacle (16-pin) | [B] |

## 3. Power
- Passive: VBUS passes through ("Power" net); no regulators [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | SuzyQ-compatible CCD access | [S] |
| REQ-2 | Debug accessory signature | Rd on both CC lines of the plug (per USB-C debug accessory mode) | [I] |

## 5. What we care about (in priority order)
1. USB 2.0 pair from plug to receptacle: 90 Ω differential, matched, minimal stubs where both orientations of the
   plug's D/SBU pins are joined [B/I].
2. Plug mechanics: the board is the plug body and must fit into a Chromebook port [I].

## 6. Constraints
- Small enough to form a dongle [I].

## 7. Parts
- Used by the reference board: USB-C plug (24-pin), USB-C receptacle (16-pin), 4 resistors [B].

## 8. Open questions and assumptions
- Exact resistor values for the CC signature (confirm from the USB-C specification and SuzyQ schematic) [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 25.76 × 11.98 mm, 7 footprints, 24 nets [B].
