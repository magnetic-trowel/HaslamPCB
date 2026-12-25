<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Antenna feeds and on-module antennas (rf-feeds, 2026-12)

Scope: how haslam recognises an antenna feed and a radio module that carries its own antenna, what it prices and keeps clear, the corpus census behind it, and the dead ends. Not here: vendor RF layout rules -> [rf](../../topics/rules/rf.md); derivations and keep-out theory -> [rf-geometry](../../topics/physics/rf-geometry.md); the other placement terms -> [haslam-physics-terms](haslam-physics-terms.md).
Keys: antenna feed, antenna section, on-module antenna, pad-free end, radio_module.py, rfline.py, AntennaSpace, feed_widths, 50 ohm width, mismatch, near field, Chu limit, antenna_section_unknown, antenna_over_board, WROOM, SMA feed

**Status:** undecided (on by default on the branch; A/B `rf-feeds-1`).

## Census: feeds and modules in the corpus

800 random corpus boards (100, then 700 more), human layouts.

- Feed from a coax jack or antenna part to an IC: 43 boards (5.4 %). Radio module with its own antenna: 45 boards (5.6 %).

| human feeds | n | median length | median width | share of the 50 ohm microstrip width | with a via | ground under the line |
|---|---|---|---|---|---|---|
| 2 layers | 21 | 11.9 mm | 0.51 mm | 0.18 | 2 | 73 % |
| 4 or more layers | 22 | 9.6 mm | 0.30 mm | 0.58 | 4 | 90 % |

- Human modules (45): 28 hang the antenna section over the edge, 11 have it within 1 mm of the edge, 5 at 1-5 mm, 1 further in. Copper covers more than 10 % of the section on 14.
- The sprint boards, before this change (stored runs of main bccc0bd, one seed): section over the edge on 8 of 17 modules (human 14), more than 5 mm inland on 8 (human 1). Feeds with a via: 5 of 8 (human 0 of 8).

## Recognition

- Feed (`circuit/structures.py` `antennas`): from the antenna part or coax jack through series passives to an IC. It counts as a 50 ohm line (`reaches`) when the far end is a radio by its part number or an RF pin; a coax jack on an amplifier or a clock output does not. A 13.56 MHz coil is no feed.
- Module (`circuit/radio_module.py`): a radio of six pads or more to which the board connects no antenna.
- Its antenna section, in this order: the footprint's own rule area; the pad-free end of the body (assumed); else unknown, reported as `antenna_section_unknown`.

## Price and geometry

- Near field (`physics/rfline.py` `AntennaSpace`): board copper inside the radius λ/2π takes room from the antenna. The free area sets the radius a of the Chu limit, Q = 1/(ka)³ + 1/(ka), and the loss is 10·log10(1 + Q·tan δ), tan δ = 0.02 of FR-4 (assumed). It ranks positions; it is no simulation. Budget: the feed's 0.5 dB.
- Feed: line loss plus the mismatch of the line the lands and stackup allow between 50 ohm ends (assumed), held at its quarter-wave peak beyond a quarter wave.
- The section takes no other part, may hang over the edge, and is a keepout for tracks, vias and pours, except where another part's connected pad already lies in it.
- Routing: a feed net gets its 50 ohm width over the board's stackup (coplanar with the pour on 2 layers), at most the narrowest land. Freerouting retries at the neck width where that does not fit.

## Dead ends and open points

- Widening feeds after routing (in `route/power_copper.py`): on four stored outputs almost no segment had room, because the pours and neighbours were already placed. The width is set before routing instead.
- A one-layer rule for feeds: not built. It can cost a connection, and one via is electrically small at 2.45 GHz.
- Not built: a reference plane kept whole under a feed on 2-layer boards; a via fence (humans: median 0.03 vias per mm on 2 layers, 1.1 on 4).
- A discrete antenna gets the near-field price only; its clearing stays the designer's.
