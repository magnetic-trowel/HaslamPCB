# Bedroom strobe that wakes deaf sleepers, even in a power cut

What wakes you at night if you can't hear the smoke alarm? The wired strobes our deaf club's members have found all die with the mains, and several live where the power fails a lot. We'd like to build about thirty of our own.

Each unit goes on a bedroom wall near the ceiling, plugged into a 12 V, 1 A adapter. It watches three dry contacts on up to 10 m of bell wire:

- the relay output of the smoke and carbon monoxide alarms already in the house. A cut wire here must be noticed
- a doorbell
- a baby monitor or spare

For the alarm it flashes white once a second at 177 candela effective, measured straight out from the wall, the figure used for sleeping rooms when the light is close to the ceiling. The doorbell and baby inputs get a much dimmer, slower pattern that nobody could mistake for fire. Never more than two flashes a second in any mode, because of photosensitive epilepsy.

A strobe doesn't wake everybody, so there should also be a socket for a bed shaker, 12 V at up to 0.5 A, pulsed one second on, one second off during an alarm.

**The flash.** We want LEDs, not a xenon tube. The eye averages short pulses, so by my sums a 20 ms flash needs a peak of about 1,950 candela. From flat white LEDs with no lens that is around 6,100 lumens: near 60 W for the 20 ms, a little over a joule each time, yet barely more than a watt on average. Neither the adapter nor the battery should have to supply that peak. The first flash and the last should match within 10 %, whatever the battery is doing. A shorter pulse is welcome, a longer one is not.

**Power cut.** After 24 hours with no mains it must still give 15 minutes of full alarm, strobe and shaker together, with a battery that has aged to 70 % of its capacity. The rechargeable cell should be a common type we can replace ourselves, in a holder or on a plug. Mains failing or returning in the middle of an alarm must not cost a flash.

**Knowing it works.** This is my real worry. Someone who can't hear a warning chirp finds out about a dead battery on the worst night. The unit should test its battery, energy storage and LEDs by itself at least once a week, in daylight and without a full flash, and show a clear amber light if anything is wrong. A button does a full test. A steady green light, faint enough to sleep beside, means all is well.

**Please think about**

- the fault where the LEDs stick on. Sixty watts continuously in a plastic box is a fire, in a fire safety product. Crashed software must not be able to cause it.
- the flash current disturbing the contact inputs or resetting the processor.
- heat over 15 minutes, in a closed plastic housing about 150 mm across, 0 to 40 °C. LEDs may be on this board, facing the room, with nothing taller beside them casting a shadow.

No Wi-Fi, no app. This adds to listed smoke alarms and doesn't replace them. LED arrangement, storage, voltages, battery chemistry and controller are all for you to choose.
