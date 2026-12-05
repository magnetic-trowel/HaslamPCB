# MNT Reform 2 protected battery pack PCB: cell carrier with protection for a portable computer

Corpus id: `reform-reform-reform2-protected-batterypack-pcb` · Source: https://source.mnt.re/reform/reform.git @ `9dcb9a8df504` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
A battery-pack board for the MNT Reform open-source portable computer [S]. From its name it holds the laptop's
cells and adds per-pack protection so the pack can be handled and connected safely [I]. Success: cells are
connected to the mainboard through protection against over-charge, over-discharge and short circuit [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Cells | in | series cell string | LiFePO4 or Li-ion cells, a few amps [A] | cell holders/tabs | [I] |
| Pack output | out | protected pack and cell taps to the mainboard BMS | a few amps [A] | wire/board connector | [I] |

## 3. Power
Cell string through protection MOSFETs to the pack output [A]. Values unknown.

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Fit the Reform 2 battery bay | mechanics of the laptop | [I] |

## 5. What we care about (in priority order)
1. Current path from cells through protection FETs: wide copper, low resistance [I].
2. Cell-tap sensing for the protector and for the mainboard's balancing [I].
3. Fault safety: short-circuit protection on the pack output [I].

## 6. Constraints
- Shape and connector positions set by the laptop enclosure [I].

## 7. Parts
- Not listed in the packet [B].

## 8. Open questions and assumptions
- Upstream text gives only the project name; parts and nets were not in the packet. Cell count, chemistry, current
  and protection IC are unknown [A].

## 9. Reference board (withhold for a description-only test)
2 copper layers, 91.0 × 66.0 mm, 38 footprints, 37 nets [B].
