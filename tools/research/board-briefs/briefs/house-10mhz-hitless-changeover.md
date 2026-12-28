# Hitless changeover for two house 10 MHz references

Our calibration lab has two disciplined oscillators. Moving from one to the other unlocks every instrument downstream. I want a box that takes both and feeds our distribution amplifier without interruption.

**Inputs, A and B:** 10 MHz sine, 0 to +13 dBm, 50 ohm, and a 5 V PPS from each. The two agree in frequency to about 1 part in 10¹⁰, but their phase relation is arbitrary.

**Outputs:** one 10 MHz sine, +10 to +13 dBm into 50 ohm, and one PPS, at least 2 V into 50 ohm, that stays in step with the 10 MHz output through a changeover.

**Changeover:** no missing cycle, and no phase step above 1 ns, even if the source in use vanishes mid-cycle. Falling level and wandering phase are failures too. Normally it may add at most 2 parts in 10¹² instability at 1 s.

A relay alone could jump the phase by 50 ns. The inputs are also nearly identical, so leakage between them becomes a slow beat that looks like drift; I need 80 dB between A and B.

Modes on a front switch: automatic, manual A or B, and maintenance, which ignores one source while it is unplugged. Health lamps and an alarm contact.

It runs from two 12 V supplies, either sufficient. With both supplies dead, the last selected source must still pass straight through; a glitch then is fine.
