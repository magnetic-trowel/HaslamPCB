# MNT Reform keyboard (v4): built-in keyboard PCB of the MNT Reform laptop

Corpus id: `reform-reform-reform2-keyboard4` · Source: https://source.mnt.re/reform/reform.git @ `9dcb9a8df504` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The source says only that the project is the MNT Reform open-source portable computer [S]; the file name identifies
this board as its internal keyboard, revision 4 [B]. Inferred: a full-width laptop key matrix with a USB keyboard
controller that connects to the Reform motherboard, possibly with backlight and a small status display [I]. Success:
every key registers without ghosting, USB HID enumerates, and the board fits the laptop's keyboard frame [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Link to motherboard | bidirectional | USB 2.0 HID (+ likely UART to the system controller) | 12 Mbit/s full speed, 5 V | internal cable connector [A] | [B/I] |
| Key switches | in | key matrix | low-speed scanning | low-profile mechanical switches [A] | [I] |

## 3. Power
- 5 V from the motherboard's USB link, regulated to 3.3 V for the controller [I]; backlight LEDs if fitted draw tens to
  hundreds of mA [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Function | laptop keyboard for MNT Reform | [S/B] |
| REQ-2 | Host interface | USB 2.0 (net tags) | [B] |

## 5. What we care about (in priority order)
1. Mechanics: switch positions follow the key layout and the case; the board is a large thin plate [I].
2. Key matrix routing on two layers: one diode per key to prevent ghosting, rows and columns reach the controller
   [I].
3. USB full-speed pair (90 Ω differential, short) with ESD protection at the connector [I].

## 6. Constraints
- Must fit the MNT Reform keyboard frame and mounting holes [I]; details not in the packet [A].

## 7. Parts
- Required or named by the source: none stated.
- Used by the reference board (free to change): part list not in the packet [A].

## 8. Open questions and assumptions
- Controller IC, backlight, display and the exact link connector are not given in the packet [A].
- Key layout and switch type [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 275.9 × 117.75 mm, 375 footprints, 225 nets [B].
