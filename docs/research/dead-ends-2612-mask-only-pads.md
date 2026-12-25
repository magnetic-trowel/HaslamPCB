<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Dead ends 2026-12: mask-only pads

Scope: footprint pads on a solder mask layer and on no copper layer, as openings for the router and the ground pour.
Not here: other December lines -> [dead-ends-2612](dead-ends-2612.md).
Keys: mask-only pad, aperture pad, solder mask opening, solder_mask_bridge, mask_openings, isMaskAperture, NPTH mask ring, exposed pad mask

## 1. Keep-out for mask-only pads in the router and the pour

**Measured and closed, no code** (2026-12-25, main fce4f3725).

- **Gap:** `route_info` in `board/kicad_scripts/pcbnew_bridge.py` exports drawn mask openings (`mask_openings`) but not
  pads that exist only on a mask layer. The router keep-outs (`constraints._mask_openings`) and the pour do not see them.
- **Rule set before counting:** fix if stored output has KiCad `solder_mask_bridge` errors naming such a pad on >= 2
  boards, or foreign copper in such an opening on >= 1 % of control boards, or a pour was dropped for one on >= 2
  boards. Copper of one net counts only if KiCad or a manufacturing rule calls it a fault. Foreign = a net that no pad
  of the same footprint has.
- **How common:** 80 of 2,500 random corpus boards (3.2 %), 58 of 1,113 control boards (5.2 %). Most are NPTH holes
  whose opening equals the hole. On 23 control boards the opening shows more than a hole. The other pads (18 control
  boards) are mainly exposed-pad openings of power packages (TDSON-8, HTSSOP, HTSOP, HSOP), then photodiodes, SMT
  standoffs, key switches, USB-C shells and one card edge. No fiducial, solder jumper, test point or net tie was among
  them; the corpus sample has one solder jumper and one logo.
- **Evidence, stored output:** 208 routed runs on 60 boards. KiCad errors naming such a pad: 0. Copper of a
  foreign net in an opening: 2 boards (0.18 %), one track each at an NPTH ring, a single net, no KiCad error. Openings
  with two or more nets: 1 board, the card edge's own contacts, as in the original. Pours dropped for one: 0.
- **Evidence, worst case:** few of those runs hold a pour, so both outer layers of one output per board were flooded
  with one net (ground), on 22 of the 23 boards. Foreign flood copper in an opening: 0 boards. KiCad errors naming such
  a pad: 0. The check does fire: a 3 mm mask-only pad placed over a track in the flood gives the error, as SMD and as
  NPTH.
- **Why closed:** these openings lie on their own part's copper, and that copper's clearance already keeps other nets
  out. KiCad (`pcbnew/drc/drc_test_provider_solder_mask.cpp`, `checkMaskAperture`) reports an opening only when it
  exposes two different nets; one exposed net is not a fault, so a keep-out for every foreign net has no rule behind it.
- **Limits:** the flood used KiCad's default clearance where the board file holds none, and one output per board.
- **Reopen if:** a board shows a `solder_mask_bridge` naming such a pad, or parts with bare openings away from
  their own copper (heatsink windows, logos) become common in the tasks.
- **Code pointer if reopened:** add the pads to `mask_openings` with their uuid; the rule for drawn openings on branch
  `housekeep/pour-mask-openings` (b3d1e4aac) then covers the pour, and `constraints._mask_openings` the router.
