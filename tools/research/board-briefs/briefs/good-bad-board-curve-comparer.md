# Curve comparer for finding dead parts on unpowered laptop boards

To find the bad part on a dead laptop board, drive a current-limited sine into a point on it, unpowered, and plot current against voltage. A diode, a capacitor and a short all draw different shapes. Compare with a good board and the odd one out is your fault.

The tester I bodged together for my repair bench works on its low ranges. On the 100k range, though, the open-probe line opens into a loop and goes wavy. The loop seems to come from about 1 nF in the surge clamp at the probe. The waviness I blame on the microcontroller's own ADC, plus working out current by subtracting two big voltages that didn't quite match.

This time I want:

- Two probes, one for the good board and one for the suspect, each on a 1 m screened lead, with a shared ground clip. The board should flip between them a few times a second so both curves look live. I leave it running all day, so ordinary relays clicking at that rate worry me.
- Sine drive around 100 Hz, up to 7 V peak either way, and adjustable down to about 1 V for delicate low-voltage chips.
- At least three source resistances, 1k, 10k and 100k.
- USB-C for power and data, under 500 mA, no other supply. Curves stream to my PC software, a couple of hundred points per cycle, voltage and current. Any microcontroller with USB is fine.

On the 100k range full scale is only 70 µA. With the leads plugged in and touching nothing, I'd like the loop to stay within 1 % of that either side of zero. I can subtract a baseline, but only for capacitance that stays put, and clamp diodes change theirs with voltage.

The catch: people forget to discharge boards. Sooner or later a probe will land on a 20 V rail with a few hundred microfarads behind it, either polarity, on any range, and the tool has to shrug it off. That's where my big clamp came from.

Probes and ground clip on the front, USB at the back. How you sense the current and what you use for switching is up to you.
