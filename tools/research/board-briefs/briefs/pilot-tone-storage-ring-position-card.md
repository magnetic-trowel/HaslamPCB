# Four-channel beam position digitizer with a built-in pilot tone

Hi,

The beam position electronics on our small electron storage ring are ageing and need replacing. There are about forty stations and each gets one card, so it has to be reproducible, not a hand-tuned one-off.

## What it measures

At each station four button electrodes look at the beam from the corners of the vacuum pipe (19 mm radius). Each gives a train of short pulses, and we only use the 500 MHz component. Position is the difference between the four amplitudes divided by their sum. With our geometry, 1 um of beam movement is what you would also see if one channel's gain changed by 0.0026 dB while the other three stood still. That number is the whole project.

Nobody can hold four RF chains that steady over a day in a rack whose air moves by several degrees. So the card makes its own reference: a clean continuous tone about 5 MHz away from the beam signal, split four ways and added to every input. Beam and pilot then pass through the same filters, amplifiers and converter, and the ratio of the two takes the drift out.

What I want to see:

- under 1 um of drift over 24 hours, with the card's surroundings moving 5 °C and no temperature control
- 0.3 um rms or better at ten readings per second
- at least 60 dB between any two channels at 500 MHz, counting the path through the pilot splitter

The drift figure applies from the input connectors onward. The 20 m cables from the tunnel are not corrected, and we accept that.

## Connections

- Four 50 ohm RF inputs. The 500 MHz component runs from -36 to -6 dBm depending on stored current. The raw pulses reach a few volts and contain energy well past 2 GHz, so something has to tame them before the first active part.
- One 50 ohm clock input carrying the ring's revolution clock, 1.157 MHz, 3.3 V logic. The RF frequency is exactly 432 times this. Sampling clock and pilot both have to be locked to it.
- One trigger input, 3.3 V logic, 50 ohm.
- Gigabit Ethernet on RJ45.
- A JTAG header and a serial console, inside the box.

## Signal chain

I expect undersampling: a 16-bit converter at somewhere between 100 and 160 MS/s, with enough analogue bandwidth to take 500 MHz directly. All four channels must sample on the same clock. A published system very like this used 15 MHz wide filters, gain adjustable over about 30 dB in 0.25 dB steps, and roughly 100 fs of clock jitter. At 500 MHz that jitter alone limits you to about 70 dB, so I would not go worse.

Choose the rate with care: some of the obvious round numbers put our signal where it can't be measured. The pilot also has to sit between revolution harmonics, away from the beam's own lines, and be adjustable in frequency and level from software.

Remember that nothing ahead of the point where the pilot joins is corrected, and neither is any change in how the pilot divides. Those few parts have to be stable by their own nature.

## Digital side

An FPGA demodulates beam and pilot on all four channels and sends:

- eight amplitudes at 10 kHz, continuously
- the same at the full revolution rate, on request (about 300 Mbit/s)
- a raw capture of at least 10 ms from all four converters after a trigger, read out afterwards

Raw data is up to 10 Gbit/s, so the capture has to be stored on the card. We write the gateware and are used to AMD 7-series tools, so please stay in that family, in a package JLCPCB can mount. Add a temperature sensor beside each RF chain; we log them.

## Power and housing

12 V from a rack supply, 11 to 13 V, with switching noise on it. I estimate 15 to 20 W and can give you 3 A. The card lives in a 1U drawer with slow fans: RF and clock connectors on the front, power and Ethernet at the back. Up to 230 x 160 mm. The hall is normally 20 to 30 °C, and the rack is outside the radiation area.

## What worries me

The FPGA, its memory and the switching supplies sit on the same board as inputs that can be as small as -36 dBm. A spur that lands on the beam or pilot bin looks exactly like the beam moving. Heat is the quieter version of the same problem: if the FPGA warms channel D more than channel A, the parts outside the correction drift apart. We may also want to put screening cans over the individual chains, so leave us that option.

Filters, amplifiers, converter, clock parts, memory and layer count are your decision. Orbit feedback, gateware and the pickups themselves are not part of the job.

Shout if anything here contradicts itself.
