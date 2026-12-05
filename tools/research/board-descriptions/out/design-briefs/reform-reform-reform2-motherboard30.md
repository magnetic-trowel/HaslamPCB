# MNT Reform 2 motherboard 3.0: main board of an open-source portable computer

Corpus id: `reform-reform-reform2-motherboard30` · Source: https://source.mnt.re/reform/reform.git @ `9dcb9a8df504` (CERN-OHL-S-2.0) · Evidence: thin

## 1. Goal
The motherboard of the MNT Reform open-source laptop [S]. It carries a plug-in processor module and connects it to
the laptop's display, storage, networking, USB, audio and battery system [I, from the corpus tags and the known
product; the packet gives no parts or nets]. Success: the laptop runs from its battery pack and an external DC
supply, charges the pack, and all ports work at their full rates inside the fixed laptop chassis [I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Processor module | both | CPU/SoM with DDR on module | high-speed SoM connector | module socket [A] | [I] |
| Ethernet | both | Gigabit Ethernet | 100 Ω pairs | RJ45 [A] | [B tag / I] |
| USB | both | USB 2.0 / USB 3.x host ports | 90 Ω pairs, 5 Gbit/s | USB-A / USB-C [A] | [B tag / I] |
| HDMI | out | external display | TMDS 100 Ω | HDMI [A] | [B tag / I] |
| Internal display | out | eDP/MIPI-derived panel link | differential | FPC [A] | [B tag / I] |
| PCIe | both | NVMe / wireless card | PCIe, 85 Ω | M.2 / mPCIe [A] | [B tag / I] |
| DC in, battery packs | in | power | ~24 V DC adapter [A]; LiFePO4 pack [A] | connectors [A] | [I] |
| Keyboard, trackball/pad, audio | both | internal peripherals | USB, analog audio | internal headers [A] | [I] |

## 3. Power
- Laptop power path: DC input, battery charger and pack monitoring, buck converters for the module and peripherals
  [I]. Voltages, currents and parts are not in the packet [A].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Purpose | main board of the MNT Reform portable computer | [S] |
| REQ-2 | Interfaces | Ethernet, HDMI, MIPI, PCIe, USB 2.0, USB 3 (from corpus tags) | [B] |

## 5. What we care about (in priority order)
1. High-speed differential links (PCIe, USB 3, HDMI, MIPI/eDP, Ethernet) with controlled impedance and matching [I].
2. Battery charging and power conversion: watts-level converters and charger in a closed chassis; heat and switching
   noise [I].
3. Mechanics: the board must match the Reform chassis (long, narrow outline, port cut-outs on the rear edge) [I].

## 6. Constraints
- Fits the MNT Reform laptop case; connector positions set by the enclosure [I].

## 7. Parts
- Not listed in the packet; part choices are open [A].

## 8. Open questions and assumptions
- Packet holds no parts, nets or specs beyond the product name and corpus tags; everything in sections 2-3 is
  inferred and must be confirmed from upstream documentation [A].

## 9. Reference board (withhold for a description-only test)
6 copper layers, 276.0 × 93.5 mm, 529 footprints, 681 nets [B].
