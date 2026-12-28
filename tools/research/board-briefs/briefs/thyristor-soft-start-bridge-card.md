# Thyristor bridge card to replace the inrush relay in a 3.6 kW rectifier

The commonest failure in our 3.6 kW single-phase battery-room rectifiers is the inrush relay welding or the thermistor cracking, after which the next power-up takes out the diode bridge. We want a card that replaces the bridge and does the soft start itself, without relay, resistor or thermistor.

**Where it sits.** Mains arrives through our 25 A fuse and EMI filter. The card rectifies it and feeds our existing boost PFC stage, which charges a 2 mF, 400 V capacitor bank. At start-up the PFC is off and the bank charges through its bypass diode to the mains peak. Connections are line, neutral, bridge plus, bridge minus, and a sense wire from the bank positive, whose negative is the bridge minus. A small connector goes to the PFC controller, which is also referenced to bridge minus: a 5 V "bank ready" signal out, a 5 V "mains lost" signal out, and an inhibit in. That controller is dead until the bank is charged, so an open inhibit must mean run.

**Ratings.** 207 to 253 V AC at full power, 47 to 63 Hz, and it must survive 264 V. Up to 18 A rms continuous, close to sinusoidal once the PFC runs.

**The ramp.** Bring the bank from empty to mains peak within 1.5 s, with no line current peak above 60 A. Only the inductance of the line and our filter, 0.1 to 1 mH together, limits each pulse. A thyristor fired near the crest into an empty bank is hundreds of amps. After the ramp the bridge has to conduct over the whole half cycle, including the small currents near the zero crossing, without dropping out.

**Dips are the real test.** At full load the bank holds up the output for only about 13 ms after mains disappears. The card has to notice the loss within half a cycle, stop firing, warn the PFC, then ramp again from whatever voltage the bank has left.

Many sites run on generators, so expect flat-topped waveforms, notches and ringing around zero crossings. A false crossing must not produce a firing pulse. Nor may a processor reset, a brownout of the card's own supply or a missing sense wire: in every fault the thyristors stay off. If the bank voltage does not rise as expected, stop and latch until mains is removed.

**Supply.** The card needs its own supply from the mains side, able to keep the logic running through a 100 ms outage. Wherever you put the thyristors, some cathodes will move with the mains relative to the logic.

**Mechanical and thermal.** Expect around 30 W in the bridge devices at full load. They bolt to the heatsink the old bridge used, along one long edge of the card, in fan-forced air at up to 55 °C. We have 120 x 80 mm. The heatsink is earthed, so basic insulation applies between it and everything live. Overvoltage category II, pollution degree 2.

Everything on the card is live, including the logic. If there is a programming header, assume someone will one day plug a laptop into it with the mains on.

You choose the bridge arrangement, the timing method and how gate power gets across. Two layers with heavier copper if the current allows it.
