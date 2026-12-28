<!-- SPDX-FileCopyrightText: 2026 HaslamPCB contributors -->
<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# The simpler round

Additions to GUIDE.md for boards in the "easy-*" domains. GUIDE.md still applies; where they differ, this file wins.

- **Simple but worth making.** 8-80 parts (most 15-50), two layers unless there is a real reason, no BGA, no DDR, no
  multi-gigabit links, ordinary parts JLCPCB stocks. Difficulty 1-3 of 5: a competent hobbyist could lay it out in an
  evening or two. One clear job, plus one interesting thing to get right (heat, a noisy neighbour, a shared supply,
  a mating connector, inrush, a small outline). Do not pile on requirements to make it harder.
- **Different from each other.** The same converter at another voltage, or the same shield with another sensor, is not a
  new board. Vary topology, load, mechanical form, user and failure to avoid.
- **Length bands:** terse, short or medium only. Aim for 4-8 numbers that matter.
- **Hats and shields:** the host fixes the outline, holes and header. Name the host and the standard (Raspberry Pi HAT or
  HAT+, Uno R3 shield, Mega, Nano, Pico, Feather, XIAO, micro:bit ...) and get its facts right from the official page:
  logic level, which rails exist and how much they can give, pins the host reserves, HAT ID EEPROM, connector height
  under a shield. Say what else must stay reachable or stack on top. Leave pin choice to the designer unless a library
  or a stacked board fixes it.
- **Power converters:** give input range, output, load behaviour and what makes it useful or unusual. Never name the
  topology if the customer would not; say why the obvious approach fails, if it does. Do the efficiency and heat sums.
- **Multi-axis motor boards:** give motor type, count, voltage, current per axis running and stalled, how many move at
  once, the control interface, feedback, and what happens on a fault or when the host goes quiet.
