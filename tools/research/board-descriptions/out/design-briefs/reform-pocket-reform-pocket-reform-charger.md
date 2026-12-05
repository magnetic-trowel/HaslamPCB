# MNT Pocket Reform charger board: battery charging and power board for a mini laptop

Corpus id: `reform-pocket-reform-pocket-reform-charger` · Source: https://source.mnt.re/reform/pocket-reform.git @ `dac3836e92c4` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
A sub-board of the MNT Pocket Reform mini laptop [S]; from its name it handles charging of the laptop's battery and
power delivery to the main board [I]. The packet lists no parts or nets, so function, interfaces and ratings are
unknown and must be taken from the Pocket Reform design before use [A]. Success: charges the battery from the
laptop's charging input and supplies system power safely [A].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Charge input | in | external power (likely USB-C PD) | 5-20 V [A] | — | [A] |
| Battery | bidirectional | laptop battery pack | Li-ion cells, several A [A] | — | [A] |
| System power | out | to motherboard | — | board-to-board / cable [A] | [A] |
| Control | bidirectional | charger/fuel-gauge management bus (I2C/SMBus) [A] | 3.3 V | — | [A] |

## 3. Power
Unknown from the packet: expect a switch-mode battery charger, power-path switching and battery protection [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fits the MNT Pocket Reform enclosure and mates with its other boards | — | [I] |

## 5. What we care about (in priority order)
1. Charging and battery currents (several amperes) through wide copper; charger switch-node hot loop [A].
2. Heat from the charger in a closed laptop enclosure [A].
3. Battery-current sensing accuracy (Kelvin sense) if a fuel gauge is fitted [A].

## 6. Constraints
- Outline and connector positions fixed by the Pocket Reform mechanics [I].

## 7. Parts
- None listed in the packet.

## 8. Open questions and assumptions
- Packet has only the project title; all function is inferred from the board name [A].
- Battery chemistry and cell count, charge input standard, charge current [A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 41.0 × 65.5 mm, 74 footprints, 62 nets [B].
