# Tiny working monitor cast inside a 2 x 2 sloped toy brick

The next building on my toy-brick railway layout is a control room, and I want the computer monitors in it to work. I cast my own special pieces in clear-tinted resin. Each monitor is a 2 x 2 brick with a 45 degree slope, and the slope is the screen: little dials moving, a line of text scrolling. Press a finger on one of the two studs on top and the picture changes. I need twenty, soldered up at my kitchen table.

The brick is 15.8 mm square and 9.6 mm high, plus the studs. I need roughly a millimetre of resin all round, and the studs of whatever the brick sits on poke up 1.8 mm into the underside, four of them on an 8 mm square pitch. So the electronics have to sit inside something like 13 x 13 mm, less than 7 mm tall, with the front half cut away by the slope. I picture one thin sheet that comes from the factory with the parts already on, snaps into a few small pieces, and those pieces stand up against each other and solder together edge to edge at right angles or at the slope. The soldered corners carry the connections as well as holding the shape; I'll 3D print a jig. How many pieces and how they lock is up to you, but a fine iron has to reach every joint.

The screen is the common 0.42 inch white OLED, 72 x 40 dots, SSD1306 type. The glass is 12.0 x 11.0 mm and 1.25 mm thick, on a 12 mm flat tail that is soldered down, not plugged. It takes nearly the whole slope, so a millimetre out of place shows. It can lie just under the surface, a few tenths of resin over it, and if it needs the room I can shave the two studs beneath it off the layout. I'll fit those last.

Power comes up through the bottom. The layout runs on the old 9 V train system, where the controller puts DC onto metal strips on the studs. I'll make two little springy contacts from phosphor bronze strip; give me two solid places to solder them, in line with the studs. Expect:

- 9 V with the knob right up, but it should be running properly by 6 V
- either way round, because the knob reverses the trains
- filthy contacts, so it drops out for a few milliseconds when someone bumps the table, and train motors on the same supply spit back into it; 12 V must not hurt it

A short dropout shouldn't blank the screen. If it does restart, it must come up on its own every time.

Heat worries me most. Resin is a blanket, the bricks are lit all day at a show, and children touch them. Keep the total under about 0.2 W at 9 V.

The chip can be any small microcontroller with enough flash for a few dozen pictures and smooth animation at 20 frames a second or better. I need to load the program and see the screen work before I pour, using a few pads I can touch with a spring-pin jig. The touch studs have resin over them, about a millimetre, and they must not trigger themselves when the supply gets noisy.

No radio, no battery, no USB socket.
