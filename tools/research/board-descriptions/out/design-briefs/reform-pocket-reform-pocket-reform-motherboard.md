# MNT Pocket Reform motherboard: main board of an open-hardware mini laptop

Corpus id: `reform-pocket-reform-pocket-reform-motherboard` · Source: https://source.mnt.re/reform/pocket-reform.git @ `dac3836e92c4` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The motherboard of the MNT Pocket Reform, a small open-hardware laptop [S]. It carries a swappable processor module
and connects it to the display, storage, USB, networking, battery and keyboard of the laptop [I]. Success: all
laptop interfaces work inside the fixed case [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Processor module | bidirectional | SoC module carrying CPU and RAM | PCIe, USB 3, MIPI, HDMI-class signals | board-to-board connector [A] | [I] |
| External ports | bidirectional | USB 2/3, HDMI, Ethernet (per corpus tags) | USB 3 5 Gbit/s, 90 Ω; HDMI 100 Ω | case-edge connectors [A] | [B/I] |
| Display | out | internal panel (MIPI) | MIPI DSI/eDP [A] | flex connector [A] | [B/I] |
| Storage | bidirectional | NVMe over PCIe [A] | 85 Ω | M.2 [A] | [I] |
| Battery, keyboard | in/bidirectional | laptop battery pack, keyboard/trackball | — | — | [I] |

## 3. Power
- Battery-powered laptop with a USB-C/DC charger [A]; rails and converters not given in the source [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Product | mainboard of the Pocket Reform mini laptop | [S] |

## 5. What we care about (in priority order)
1. High-speed links (PCIe, USB 3, MIPI, HDMI): controlled impedance and pair matching [B/I].
2. Battery power path and charging currents of several amps [I].
3. Fit in the fixed laptop case: connector and mounting positions are set by the enclosure [I].

## 6. Constraints
- Board outline, mounting holes and connector positions follow the Pocket Reform case [I].

## 7. Parts
- No parts list in the packet.

## 8. Open questions and assumptions
- The packet gives only the product name; interfaces come from corpus tags. Everything beyond that is [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 151.0 × 88.0 mm, 443 footprints, 618 nets; partially routed in the corpus copy; corpus tags
diff-pairs, ethernet, hdmi, mipi, pcie, usb2, usb3 [B].
