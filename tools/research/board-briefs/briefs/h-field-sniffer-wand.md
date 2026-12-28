# H-field sniffer wand with built-in preamp

**Need.** Boards come back from the test house with radiated-emission failures. We have to find which loop or cable is responsible, on our own bench, with a tinySA-class spectrum analyser. A scope ground clip bent into a loop finds something but picks up electric field as readily as magnetic, so it points at the wrong place. Commercial probe sets work; we want one per bench.

**What it is.** A single PCB shaped like a wand. Loop at the tip, amplifier in the handle, SMA at the far end into 50 ohm. The board is also the tool: fingers hold it, no case, just heat-shrink over tip and neck.

**Loop**

- About 10 mm diameter, made in the copper of the board and electrically shielded.
- Magnetic response at least 25 dB above electric response up to 1 GHz.
- Smooth, repeatable response from 1 MHz to 1 GHz. Up to 3 GHz it only has to find peaks: a loop this size stops being electrically small up there, so some ripple is accepted, a deep notch is not.
- Relative readings only. No absolute calibration, but two wands from one batch should agree within 2 dB below 1 GHz.

**Gain**

- 30 dB, ±2 dB to 1 GHz, and not less than 24 dB at 3 GHz. Noise figure 5 dB or better.
- The loop gives less the lower you go: 1 mA in a trace 5 mm away yields only some 20 µV at 1 MHz. The same tip held over a buck converter's switching node can deliver tens of millivolts, which 30 dB turns into compression and false harmonics. Provide a switched low-gain or bypass setting so the user can tell real peaks from overload.
- Output never above +10 dBm at either setting. That is the analyser's damage limit.
- Stable with the output open, shorted or cabled, with a hand anywhere on the wand, and with the tip flat on a copper plane. Input and output are centimetres apart on one board and the whole thing is held in strong fields. An amplifier that oscillates only when gripped is the failure we expect.

**Power**

- Cells in the handle that any supermarket sells, 8 hours' use, 80 mA maximum. Alternatively 5 V fed up the coax by an external bias tee. Both may be present at once; neither may push current into the other.
- No DC on the SMA when running from cells.
- Noise from any converter on the board would show up in exactly the band we search. Prove it is absent or don't use one.
- Power switch, plus an LED that shows on, and low battery.

**Mechanical**

- Tip and neck: no wider than 15 mm, at least 60 mm long, no components, bare board thickness, to get between tall parts.
- Handle up to 35 mm wide, whole wand under 170 mm.
- Tip will touch live circuits up to 60 V DC, and all probe copper is at analyser ground. No exposed copper anywhere on the tip or neck, edges included. Not for mains.

**Open.** Shield construction, amplifier devices, cell type, how gain is switched, whether the amplifier needs a can. Four layers expected. Separate E-field tips and smaller loops are out of scope.
