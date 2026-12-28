# Light-gated range switch for picoamp photocurrents

Plug-in board for our photodiode amplifier, which covers picoamps to hundreds of microamps by swapping feedback resistors. Off-the-shelf solid-state relays put 0.6 to 1 pF between their LED and the signal, and every range change kicks charge into the input. We want each switch turned on by light alone: a transmitting LED, a plastic guide about 40 mm long, and a second LED used as a tiny solar cell that charges the MOSFET gates.

**Switching**
- Four independent channels. One side of all four joins at the amplifier's summing node, near 0 V. The other sides come out separately and may sit anywhere within ±10 V.
- Current up to 1 mA. On-resistance under 20 ohm.
- On or off within 2 ms.

**What the signal may see**
- Off leakage per channel: under 1 pA at 10 V, 23 °C, dry lab air. A bench prototype managed only a few hundred gigaohms, and its own circuit board was the limit.
- Control to signal: under 10 fF per channel.
- Charge injected per transition: under 0.5 pC.
- Thermal voltage across a closed switch: under 2 µV.

**The light link**
- Expect very little. A violet LED into a green one returned about 1/4000 of the drive current in the prototype, and roughly 2 V when unloaded. Many small MOSFETs barely conduct at that.
- No electronics on the receiving side that need a supply or a clock.
- One channel's light must not half-open its neighbour. Room light must not either; a cover is acceptable.
- Guides are 3 mm plastic rod, cut and fitted by hand. The board should hold both ends in line.

**Host side**
- 5 V supply, 100 mA maximum, and four 3.3 V logic lines. All channels off if the lines float.
- The host offers a guard output that follows the summing node.
- Control pins at one end, signal and guard pins at the other. Up to 90 x 50 mm, 15 mm tall.

Boards can be cleaned and baked after assembly. LED colours, MOSFETs, pin style and any use of the guard are open. The amplifier and its resistors are not part of this job.
