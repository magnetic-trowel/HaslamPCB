# Differential probe for looking at the hot side of power supplies

Sooner or later every student in my evening repair class wants to see the drain of the switching transistor in a mains supply. The scope is earthed, the primary is not at earth, and the usual answer (cutting the scope's earth pin) is the one thing I forbid. We need a few differential probes good enough to be trusted and cheap enough that a student may own one.

**Inputs.** Two shrouded 4 mm safety jacks, red and black, board-mounted, taking ordinary silicone test leads. Either input may sit up to 1000 V peak from earth, and the difference between them may be up to ±1000 V. The working rating I intend to print on the case is 600 V rms, CAT II. Mains-borne surges of about 4 kV must not flash over. Each input should load the circuit with at least 4 megohms to earth and only a few picofarads.

**Output.** One BNC, sourced from 50 ohms. The nominal ratios of 1:500 and 1:50 apply into a 1 megohm scope; into a 50 ohm input everything halves, and the output must still reach full scale. So 1000 V gives ±2 V open or ±1 V terminated. In the 1:50 range full scale is ±100 V.

**That low range is where most cheap probes disappoint.** It limits only the *difference*. Students will use it to look at a 12 V gate drive whose reference is swinging by 400 V, so both inputs still have to accept the full 1000 V to earth. Do not give me a 1:50 position that clips on common mode.

What I'd call success:

| | 1:500 | 1:50 |
|---|---|---|
| Bandwidth, -3 dB | 50 MHz | 20 MHz or better |
| Noise referred to the tips, full bandwidth | under 150 mV rms | under 50 mV rms |
| DC gain error after adjustment | 1 % | 1 % |

Common-mode rejection matters more to me than bandwidth. After trimming I want 80 dB at mains frequency, 60 dB at 1 MHz and 35 dB at 10 MHz. Consider what that implies: 60 dB is a one-part-in-a-thousand match between the two sides, and the capacitance across the top of a high-value divider is a couple of picofarads, so a few femtofarads of difference is the whole allowance. The circuit board itself, a nearby shield, the case lid and a finger on the case are all bigger than that. Whatever strays exist must be equal, stable, and still equal after the box is closed. Trimming is acceptable, but by one person with a square-wave generator and a plastic screwdriver, reaching the adjustments with the high-voltage side covered.

The same divider has to be long for the voltage. Ordinary chip resistors and capacitors run out of voltage rating long before they run out of watts, and their value shifts slightly with voltage, which also spoils the match. Clearance and creepage must suit 600 V rms between the input section and everything the user can touch. Pollution degree 2 is fine; it's an indoor classroom, 10 to 35 °C.

**Be clear about safety.** This is not an isolated probe. The dividers are the only thing between the mains and the scope's ground, and that ground is also the BNC shell and the USB shell. Somebody will power it from a battery bank with the BNC unplugged and touch the shell. In that situation the current must stay harmlessly small, and one shorted component in a divider must not change that. Print the rating and "not isolated" on the board.

Power is USB-C, 5 V, from the scope's front port or a wall adapter, 500 mA at most. The amplifiers will want a negative rail as well. After the divider, a 12 V gate drive may be only a few hundredths of a volt, so converter ripple reaching it will look like hash on the student's circuit.

There should be a range switch with an LED for each position, and an over-range light which catches events as short as a microsecond and holds long enough to be seen. It needs to respond when either input exceeds its limit to earth as well as when the difference does, because an overloaded front end can show a perfectly believable wrong waveform. No microcontroller needed, though I won't object to one if it is silent.

The case is a slim, handheld plastic box: jacks on one short end, BNC and USB on the other, board no larger than about 150 x 60 mm. Four layers are fine. The amplifier arrangement, how the ranges are switched and whether you add shielding are up to you. I accept that the permitted input voltage falls at high frequency; tell me the curve so I can put it on the label.
