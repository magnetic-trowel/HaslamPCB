# 150 A electronic breaker for a graphics card repair bench

Dead graphics cards reach our after-school electronics club by the box. Some have a bad fan, and some have a dead short across the 12 V input. Reviving them is this year's project for a group of sixteen to eighteen year olds. The bench supply is a surplus 2 kW server unit: 12.2 V, more current than anyone in the room has handled before. Last term it turned a shorted power stage into a hole in the board before its own protection reacted.

I want a block that sits between that supply and the bench's power distribution board, and that lets go before anything burns.

**How it is used.** Most of the time there is one card on the bench, anywhere from 75 W to 600 W. At the end of a project we run three of them together for an hour, which is where the 150 A continuous figure comes from. A student sets the trip level on the block itself with a knob or switch that has clear marked steps, from 40 A up to 160 A, and presses a button to arm it. After a trip it stays off until somebody presses the button again. All of that has to work with no computer connected.

**What it has to do**

- Carry 150 A continuously in a 30 °C room. A small fan is allowed, but I would like it to survive the fan being unplugged, either by coping or by shutting itself down.
- Bring the output up gently. Three cards plus the distribution board can present 10,000 uF or so, and plugging that into a stiff supply currently makes a bang. If the output is already shorted when the button is pressed, it should refuse or give up without damage.
- On a hard short, start turning off in less than a microsecond from the moment the current passes the short-circuit threshold.
- On an ordinary overload, be more patient. A healthy 600 W card can jump to about twice its rated power for a tenth of a millisecond, and with the knob at 60 A that must not trip it. An overload that lasts more than a few milliseconds should.
- Have an emergency stop input: a normally closed loop on 2 m of wire. If the loop opens, or the wire falls off, the output goes off without software being involved.

**Connections.** The supply and the distribution board each connect with heavy cable and ring lugs, about half a metre per side, so I need proper bolted terminals that will not work loose or put the bolt torque into soldered chips. I have not decided whether the negative cable should land on the block or run straight past it. Tell me which you need. There is a 200 A strip fuse at the supply already, as the last resort.

For teaching I want to plot what happens: input and output voltage, total current, power, temperature, and why it last tripped. A 3.3 V I2C or PMBus header to our little Linux logger is enough. The logger has its own supply and shares ground with the bench. A few tens of readings a second would do, and 3 % on current is fine. On the block itself: a light for armed, a light for tripped, and one that shows the switch has failed closed, because a breaker that cannot open is worse than none.

**Where I expect trouble.** No single switch I know of will carry this, so several will be in parallel. At a fraction of a milliohm each I doubt they will share fairly, either in steady running or during the slow start. Then there is the turn-off. With 0.4 uH or so in the supply cable and possibly 300 A flowing, the energy has nowhere to go when the switch opens. The compact parts rated for this job tend to die at around 20 V, which leaves less than 8 V of room above the supply. The output cable does the same thing in the other direction and pulls the output below ground.

Whether you use integrated electronic fuses that are meant to be stacked, or a hot-swap controller with separate transistors, is up to you, and so is the way you absorb the spike. However many switches you settle on, show me the heat sums. The block will be screwed to a plywood panel, with a clear guard that leaves only the knob, button and lights within reach, so size is not critical, though I would like it to be no bigger than a paperback. Four layers and heavier copper are fine. The parts should be ones we can still buy in two years, because sooner or later a student will destroy one.

I do not need reverse polarity protection, 48 V support, or individual outputs per card.
