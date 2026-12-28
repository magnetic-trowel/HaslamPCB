# Heater controller for a skipper CCD cryostat that the CCD can't hear

A university group's cryostat heater shows up in their images. I've mostly built guitar pedals, so can I borrow your brain?

They run a skipper CCD, which reads charge to well below one electron. A cooler pulls it cold and a resistive heater holds it at 135 K. The heater wires run right alongside the readout wires for half a metre inside the vacuum can, so anything on them ends up in the picture. The present controller chops 24 V at 5 kHz and you can see it.

What I need on one board:

- Input: 24 V ±5 % lab brick, output floating
- Heater: 16 ohm, floating, on 3 m of cable. Full 25 W for warm-up, 2 to 5 W while taking data
- Temperature: a four-wire Pt1000 on similar cable, at most 100 uA so it doesn't warm itself. Holding within 10 mK over an hour would be great; that's about 4 uV of signal
- A second, separate Pt1000 just for protection
- USB to the logging PC, any microcontroller you like

The quiet part matters most at 2 to 5 W. I'm aiming for under 1 mV rms across the heater from 10 Hz to 1 MHz. The CCD integrates for tens of microseconds, so 10 to 200 kHz is the worst place to leave anything. I'd assumed a fast buck and lots of filtering, but I've read that some go into bursts at light load, which lands in that band. Linear, or a mix, is fine; just mind the heat.

The other thing that scares me is current that leaves on both heater wires and comes home through the cryostat, which is earthed. So the heater side has to be isolated from the sensors and the USB, and the isolation itself mustn't pump noise across.

The sensor costs more than my car. Above 310 K, or with a broken or shorted protection sensor, the heater must switch off and stay off, even if the firmware has hung or the main power transistor has failed short. Firmware can do the 1 K per minute ramp.

It sits in a vented metal box. Four layers is fine. What would you do?
