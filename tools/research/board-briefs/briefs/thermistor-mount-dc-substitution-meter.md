# Power meter for old thermistor mounts, checked with a DC voltmeter

Old temperature-compensated thermistor mounts such as the HP 478A are still good RF sensors. I want a meter for mine that I can verify with a good DC voltmeter. Bias a thermistor until it heats itself to exactly 200 ohm, apply RF, take away DC until it is back at 200 ohm, and the DC power removed equals the RF power absorbed. A second thermistor in the mount sees only ambient temperature and gets its own identical loop. Each needs about 13 mA, or 2.5 V, in a warm room.

I want 10 µW to 10 mW, within 0.5 % of reading plus 0.2 µW during the ten minutes after zeroing. That is the electronics alone; the mount's calibration factor is my problem. It should also take 100 ohm mounts, chosen by something I can't knock by accident, since a 200 ohm element driven to 100 ohm may not survive.

The difficulty is that 0.2 µW is an 8 µV change in 2.5 V. Subtracting two voltmeter readings, I mostly saw drift. Copper in the 1.5 m mount cable, warm solder joints and any current shared between the two loops all look like RF. I'll make the cable with as many conductors as you ask for. Assume the mount body is earthed through the RF source and may be tied to one end of an element.

Each loop closes around a hot bead with a thermal lag, and the bead starts cold at well over a kilohm. It must start reliably, settle within a second, and never oscillate, because an oscillating loop reads as plausible power. The meter may never put more than 45 mW into either element, including at switch-on, with a broken sense wire, or if the cable is pulled out live. Loss of balance needs a lamp.

Give me binding posts for both loop voltages, so my voltmeter and a pencil can reproduce the displayed answer. A metre of test lead must not upset the loop.

Supply is a floating 15 V adapter, 12 to 18 V. I need a small display, a zero button, and USB for logging, isolated from the measurement. The bench is at 18 to 28 °C.
