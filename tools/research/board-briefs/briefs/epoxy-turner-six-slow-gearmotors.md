# Six-station turner for curing epoxy

Tumblers and fishing rods coated with epoxy have to keep turning for about 24 hours while it sets. If one stops during the first few hours, the resin sags into a lump on the underside and the piece is scrap. My present rig is six motors on one cheap speed controller, so they all turn at different speeds, and one jammed cup slows the others.

**The new rig.** Six stations along a 1.2 m bench, each with its own small 12 V brushed gearmotor. The motors reach about 9 rpm at 12 V, draw up to 60 mA when turning a cup, and pull around 0.5 A if stalled. They have two wires and no encoder, and I don't want to add one. The control board sits at one end, so the longest motor lead is about 1.5 m. Each motor should plug in separately.

**What I want at the front.** For each station, a knob for speed, 1 to 6 rpm, with an off position at the bottom, and a light that shows running or jammed. Nothing else: no screen, no app.

**Steady means steady.** A mug with a handle, or a rod with its reel seat, is heavier on one side. It drags the motor while the heavy side climbs, then tries to run ahead on the way down. Over that cycle the current moves between roughly 10 and 60 mA, and I still want the speed to hold within 5 % all the way round. I worked out why simply setting a voltage won't do: the winding is about 24 ohms, so that change in current shifts the voltage the motor really feels by 1.2 V, and one rpm is only worth about 1.3 V. So the board has to work out each motor's real speed from its two wires; how is up to you. The motors differ a little from each other, and I don't mind trimming each station once with a stopwatch.

One caution there. The brushes are noisy, the leads run side by side, and the other five motors will be switching while you try to measure one of them. At 1 rpm, 5 % is about 65 mV.

**When things go wrong.** If a cup jams, that station should give up within a couple of seconds, show it on its light, and leave the other five undisturbed. It can try again now and then by itself, gently, because the gearboxes strip. After a power cut everything must start again at the speeds on the knobs, without anybody pressing a button; I'm usually asleep.

**Power** is a 12 V, 1.5 A wall adapter. That is plenty for six running motors, but not for six starting at once, so please deal with that.

The bench is in a spare room next to a bedroom, so no whistling or ticking from the motors. The room is between 15 and 35 °C, and nothing on the board should get more than warm.

The board goes behind a front panel, so the six knobs and lights should be in a row along one edge, spaced for normal fingers. The rest is up to you: the microcontroller, whether there is one motor chip per station or something simpler, and the plugs. Low cost matters more than small size. I can load firmware if you leave me a way in.
