# PowerRiser v2.2: passive Lenovo Tiny 5 riser to an open-ended PCIe x8 slot plus an M.2 NVMe slot

Corpus id: `pcbcorpus-nandfarm-powerriser-powerriser-v2-2` · Source: https://github.com/nandfarm/PowerRiser @ `40b768cad5bf` (CERN-OHL-S-2.0) · Evidence: rich

## 1. Goal
A passive riser card for Lenovo Tiny 5-series mini PCs (ThinkCentre M720q, M920q, M920x, ThinkStation P330 Tiny) that
plugs into the proprietary motherboard PCIe connector and provides a standard open-ended x8 PCIe slot plus an extra
M.2 NVMe slot (2230/2242) [S]. It replaces Lenovo risers FRU 01AJ940, 01AJ902, 01AJ929 [S]. Users are home-lab
builders adding NICs, HBAs or GPUs [I]. Success: cards and NVMe drives enumerate and run at full link rate, and the
board clears other expansion boards inside the chassis [S/I].

## 2. Inputs and outputs
| Port | Direction | What | Level / rate / current | Connector or form | Tag |
|---|---|---|---|---|---|
| Host connector | bidirectional | Lenovo Tiny proprietary PCIe interface: 8 lanes to the slot, 4 lanes to NVMe, two reference clocks, PERST#, WAKE#, CLKREQ#, SMBus, +12V, +3V3, +3V3_S5 | PCIe Gen3 8 GT/s [I], 85 Ω differential | card-edge into the motherboard connector (silk: 1 mm pitch, 3.6 mm depth) [B] | [S/B] |
| PCIe x8 slot | bidirectional | 8 TX + 8 RX lanes, REFCLK, sideband, 12 V and 3.3 V | electrically x8; open-ended to accept x16 cards | open-ended x8 PCIe slot (98-pin, 1.0 mm) | [S/B] |
| M.2 slot | bidirectional | 4-lane PCIe NVMe, REFCLK, CLKREQ# | PCIe Gen3 x4 [I]; NVMe only, no SATA | M.2 key M socket for 2230/2242 | [S/B] |
| LED | out | power indicator | — | — | [B] |

## 3. Power
- Passive: +12V and +3V3 pass from the host to the slot; +3V3 feeds the M.2 drive (up to ~2.5-3 A peak for NVMe)
  [B/I]. The slot's 12 V supply is limited by the host (the Tiny's power budget) [A].
- Only a few decoupling capacitors; no regulators [B].

## 4. Requirements
| Id | Requirement | Value | Tag |
|---|---|---|---|
| REQ-1 | Host systems | Lenovo Tiny 5 (8th/9th gen): M720q, M920q, M920x, P330 Tiny | [S] |
| REQ-2 | Slot | open-ended x8 PCIe accepting x16 cards (electrically x8) | [S] |
| REQ-3 | M.2 | NVMe only, 2230 and 2242 lengths | [S] |
| REQ-4 | Mechanical | clear the WiFi/BT expansion board; only the front antenna bracket is removed | [S] |
| REQ-5 | Lane split | 8 lanes to slot + 4 lanes to M.2 | [B] |

## 5. What we care about (in priority order)
1. PCIe Gen3 lanes: 85 Ω differential, intra-pair skew matched, lanes kept apart from each other (TX vs RX) and from
   the reference clocks; minimal vias and stubs since the riser adds loss between host and card [I].
2. Reference clocks (CLK_PCIE, CLK_NVME): 100 MHz HCSL pairs, 85-100 Ω [I].
3. Power paths: 12 V for the slot card and 3.3 V for the NVMe drive at several amps; plane or wide copper from the
   host fingers to both connectors [I].
4. Mechanical fit: slot and M.2 positions dictated by the chassis, the bracket and the WiFi board clearance [S].
5. Sideband: SMBus, PERST#, WAKE#, CLKREQ# (ASPM issues with some drives point to correct CLKREQ# handling) [S/I].

## 6. Constraints
- Board shape and edge-connector position fixed by the Lenovo Tiny chassis and motherboard connector [S].
- M.2 drive lengths 2230/2242 only [S].

## 7. Parts
- Required or named by the source: open-ended PCIe x8 slot, M.2 NVMe socket [S].
- Used by the reference board (free to change): AS0BC21-S30BM-7H M.2 socket, 98-pin 1.0 mm PCIe x8 slot (3183 series) [B].

## 8. Open questions and assumptions
- Lenovo connector pinout and maximum 12 V current [A].
- Whether AC coupling for the NVMe lanes sits on the host side (the board has only 3 capacitors) [B/A].

## 9. Reference board (withhold for a description-only test)
4 copper layers, 119.05 × 23.0 mm, 22 footprints, 101 nets; 5 resistors, 3 capacitors, 1 LED; silk lists compatible
systems including NEC Mate MC-3/4/5 [B].
