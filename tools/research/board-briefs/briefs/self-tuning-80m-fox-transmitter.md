# Replacement 80 m fox transmitter that tunes its own antenna

Two of the five hidden transmitters ("foxes") our radio-orienteering club uses for 80 m events are dead. They were built years ago around a clock synthesiser chip that is no longer made, and nobody misses the DIP switches or the trimmer on the antenna tuner. I'd like one new board that we can build six of, five plus a spare.

For anyone who hasn't run one of these: the five boxes sit out in the woods on the same frequency and take turns. Each sends its Morse identifier (MOE, MOI, MOS, MOH, MO5) for one minute, then stays quiet for four. Runners with direction-finding receivers have to find them all. We set the clocks and put them out the day before, and they must wake at the programmed start.

**Transmitter.** Any frequency from 3.510 to 3.600 MHz in 1 kHz steps, within 100 Hz of where it says. On/off keyed Morse with shaped edges, so it doesn't click across the band. Output selectable at roughly 0.3, 1 and 3 W. Harmonics and other spurious at least 43 dB below the carrier.

**Antenna.** This is the reason I'm writing. We throw a wire up a tree, 5 to 8 m of it, with a few 2 m counterpoise wires on the ground. That is a tiny fraction of a wavelength. By my estimate the wire looks like 30 to 50 pF, so around 900 to 1500 ohms of capacitive reactance, in series with somewhere between 15 and 80 ohms that is nearly all ground and coil loss. When it rains, or a wet branch leans on the wire, resonance moves by more than the antenna's bandwidth and the signal collapses. Someone then walks out and turns the trimmer, which gives the location away.

I want the board to find resonance itself when we deploy it, and correct itself before or during each transmission for the rest of the event. A deployment tune can take 30 seconds; a touch-up shouldn't spoil more than the first couple of seconds of a slot. How you do it is up to you: switched coils or capacitors, something motorised, or a trick I haven't thought of. It must not need power to hold its setting between slots.

Do take the voltage seriously. At 3 W into a good ground I get over 900 V peak at the bottom of the wire, and our old trimmers used to arc. Whatever switches the tuning parts sees that too, and its own capacitance and loss count against a coil that needs to be good. The output stage has to survive the wire falling off, or lying on wet ground, at full power for a whole minute.

**Timekeeping.** All five must stay within half a second of true time for 48 hours after being set, from -10 to 40 °C, or two foxes talk over each other. That works out at under 3 ppm. The timekeeper lives beside a kilovolt of RF, and on the old boards strong RF sometimes reset the clock, which ruins an event quietly.

**Setting up.** I'd like to do everything from a phone, over Bluetooth LE or a small Wi-Fi page: which fox it is, frequency, power, start and finish, set the clock. The wireless only needs to be awake for a few minutes after a button press. One button and a couple of LEDs should be enough to tell a helper in the forest "clock set, antenna tuned, battery good" without a phone. A USB-C port for firmware, inside the box, is welcome. The processor is your choice.

**Power.** A three-cell lithium-ion pack, 9.0 to 12.6 V, about 2.6 Ah, with its own protection board; we charge it off the board. Expect about half an amp while the key is down at 3 W. It has to cover two 6-hour event days after a week on the shelf (we set the clocks again before the second day), and the waiting current should be under 50 µA so a box forgotten over the winter isn't flat in spring. The battery connector will get plugged in backwards at some point.

**Box.** A sealed plastic box, with the board next to the battery and no larger than 100 x 80 mm. There's 35 mm above the board, so a decent coil fits, but the battery and wiring are metal and close by. The antenna and counterpoise terminals go on one short side. The button, LEDs and battery connector go on the opposite side, because the person pressing the button shouldn't be near the hot end. There are no vents, so the 3 W setting has to live with still air. It will get damp inside eventually.

I'm happy to wind a coil or two on a bought core or former, but not to select parts or align anything on a bench. SMD is fine. We don't need reception, voice, 2 m operation or GPS.
