# DC to 2 MHz clamp-on current probe for a school electronics club

The current clamps a school can afford stop at 200 kHz, too slow to show the inductor current in the motor drivers and switching converters my students build. I'd like us to build ten proper ones, the kind where a winding on the core cancels the field from the wire.

The printed pistol-grip body and the magnetics are already done. The core is a split ferrite with a 2 mm gap in its fixed half, and that half carries a 100-turn compensation winding of 1.5 ohm and about 0.4 mH when closed. A small field sensor goes in that gap, right at the front of the board, on its leads if need be. Hall or another type is your choice.

What we need from it:

- 100 mV per amp into a 1 Mohm scope input through a BNC, for ±30 A, DC or peak, held indefinitely.
- DC to 2 MHz (-3 dB), 2 % gain accuracy at DC, and noise under 15 mA RMS over the full bandwidth.
- A degauss button and an auto-zero button. After both, with the probe held still, zero should stay within 50 mA for ten minutes.
- A light that says "don't believe this" when the current is beyond range.

The part I can't solve is the handover. At high frequency the winding is simply a transformer. At DC the amplifier must do all the work, 300 mA in either direction at full scale. The two cross around a kilohertz, and a bump there would look like something real in a student's circuit. I want the response flat within 0.5 dB through that region and less than 5 % overshoot on a step.

Power is USB-C from the scope's front port: 5 V, sometimes 4.5 V at the handle, and never more than 500 mA. A Hall sensor's signal for 10 mA in the jaw is only microvolts, and it sits next to that current, any converter you add, and the fast-switching wire being measured.

The board must fit 120 x 30 mm, narrowing to 14 mm for the first 25 mm at the jaw. We only clamp insulated wire in circuits below 60 V.

I'd rather it had no firmware.
