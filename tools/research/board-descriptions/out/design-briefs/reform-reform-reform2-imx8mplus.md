# MNT Reform i.MX8M Plus processor module: compute module adapter for the MNT Reform laptop

Corpus id: `reform-reform-reform2-imx8mplus` · Source: https://source.mnt.re/reform/reform.git @ `9dcb9a8df504` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The source says only that MNT Reform is an open-source portable computer [S]. From the file name and the board's
size, net count and interface tags, this is the processor-module board for the NXP i.MX8M Plus variant of the Reform:
it carries the SoC (or an i.MX8M Plus SoM) and presents its interfaces to the Reform motherboard [I]. Success: the
laptop boots with this module and its PCIe, Ethernet, display, camera and USB links work [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Motherboard interface | bidirectional | power in; PCIe, Gigabit Ethernet, HDMI/display, MIPI, USB and low-speed buses | multi-Gb/s lanes | Reform processor-module connector (SO-DIMM-style edge, [A]) | [B/I] |
| Processor side | bidirectional | i.MX8M Plus (or SoM) | — | module connector(s) [A] | [I] |

## 3. Power
- Supplied by the Reform motherboard; local regulation depends on whether a SoM is used [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host system | MNT Reform portable computer | [S] |
| REQ-2 | Processor | NXP i.MX8M Plus | [I] |

## 5. What we care about (in priority order)
1. High-speed lanes passing through the module (PCIe, HDMI, MIPI DSI/CSI, Ethernet MDI or RGMII): controlled
   differential impedance (85-100 Ω), matched pairs, continuous reference planes [B/I].
2. Power delivery from the motherboard connector to the processor with low impedance [I].

## 6. Constraints
- Must match the Reform processor-module mechanical and pin interface [I].

## 7. Parts
- Used by the reference board: 35 footprints only, suggesting connectors and a module rather than a bare SoC [B/I].

## 8. Open questions and assumptions
- No parts or net names were supplied in the packet; module type, connectors and pinout are unknown [A].
- Whether a commercial i.MX8M Plus SoM sits on this board [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 50.0 × 67.75 mm, 35 footprints, 316 nets; corpus tags diff-pairs, ethernet, hdmi, mipi, pcie [B].
